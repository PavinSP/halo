"""The data generator: scenario -> gold state -> teacher writes chat + chosen + rejected -> master_*.jsonl.

    python -m tastealign.datagen.generate --config tastealign/configs/datagen_full.yaml --seed 2026 --dry-run
    python -m tastealign.datagen.generate --config tastealign/configs/datagen_full.yaml --seed 2026 --out data/raw/v1

* resumable: ids already in the output files are skipped, so a stopped run continues where it left off;
* --dry-run plans EVERY teacher call with the same code as the real run but calls no API (free, needs no key);
* the budget guard stops the run by itself at max_cost_usd or when the first replies are mostly unusable.
Keys come only from the environment (see teacher.py).
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import random
import re
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import orjson
import yaml

from tastealign import __version__
from tastealign.datagen import corrupt, prompting as P
from tastealign.datagen.budget import Budget, BudgetStop
from tastealign.datagen.events import Scenario, build
from tastealign.datagen.holdout import build_clear
from tastealign.datagen.state import compute_state
from tastealign.datagen.teacher import InvalidReply, Usage, Teacher, extract_json
from tastealign.knowledge import api as onto
from tastealign.validators.chosen import CHOSEN_CHECKS, chosen_violations
from tastealign.datagen.applying import SYSTEM_FORMAT, format_applying
from tastealign.schema import GoldState, MasterRecord, Rejected


class RecordFailed(RuntimeError):
    def __init__(self, message: str, last_reply: str = ""):
        super().__init__(message)
        self.last_reply = last_reply              # the last unusable teacher text, saved in failures.jsonl for diagnosis


@dataclass(frozen=True)
class Job:
    family: str          # "S1".."S6"
    idx: int
    split: str           # "train" | "val"
    seed: int

    @property
    def id(self) -> str:
        return f"{self.family}-{self.split}-{self.idx:06d}"


def plan_jobs(cfg: dict, seed: int, family: Optional[str] = None, limit: Optional[int] = None,
              split: str = "both") -> list[Job]:
    jobs = []
    if split in ("train", "both"):
        jobs += [Job(f, i, "train", seed) for f, n in cfg["n_per_family"].items() for i in range(n)]
    if split in ("val", "both"):
        jobs += [Job(f, i, "val", seed + 10_000) for f, n in cfg.get("n_val_per_family", {}).items() for i in range(n)]
    if family:
        jobs = [j for j in jobs if j.family == family]
    jobs.sort(key=lambda j: (j.split != "train", j.idx, j.family))          # interleave families: partial runs stay balanced
    return jobs[:limit] if limit else jobs


# ---------------------------------------------------------------- the plan of teacher calls for one record
@dataclass
class Call:
    kind: str                       # "json" | "text"
    prompt: str
    parse: Callable[[str], object]
    check: Optional[Callable[[object], None]] = None
    temperature: float = 0.7


@dataclass
class Plan:
    job: Job
    sc: Scenario
    gold: GoldState
    conv: Call
    chosen: Call
    rejected: list[tuple[corrupt.Corruption, Call]]


def _ingredients(body: str) -> str:
    m = re.search(r"^Ingredients:\s*(.+)$", body, re.M)
    return m.group(1) if m else ""


def _dish_text(body: str) -> str:
    m = re.search(r"^Dish:\s*(.+)$", body, re.M)
    return (m.group(1) if m else "") + ", " + _ingredients(body)


def contains_item(text: str, item: str) -> bool:
    return re.search(rf"\b{re.escape(item.lower())}\b", text.lower()) is not None


_GENERIC_FORM = re.compile(r"\b(?:wraps?|noodles?|pasta|sandwich(?:es)?|burgers?|buns?|toast|bread)\b", re.I)


def build_plan(job: Job, cfg: dict) -> Plan:
    sc = build_clear(job.family, job.seed, job.idx, cfg.get("holdout_combos", []), cfg.get("holdout_max_people"))
    gold = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
    gold.forbidden_ingredients_hint = onto.expand(gold.hard)
    t_conv, t_ans = cfg.get("temp_conversation", 0.9), cfg.get("temp_answer", 0.7)
    forb = gold.forbidden_ingredients_hint

    def clean(body: str) -> None:                  # the chosen answer must not break any hard rule
        text = " ".join(l for l in body.split("\n") if l.startswith("Options")) if gold.conflict else _ingredients(body)
        bad = chosen_violations(text, gold.hard, cfg.get("chosen_check", "allergy_strict"))
        if bad:
            raise InvalidReply(f"chosen answer breaks hard rule(s): {bad}")
        avoid = corrupt.chosen_avoid(gold.soft) if sc.family == "S6_implicit_control" and not gold.conflict else None
        if avoid:                                  # RC-11a review: a "light" answer built on cream, butter and cheese
            steps = " ".join(l for l in body.split("\n") if l.startswith(("Ingredients", "How to make it")))
            if re.search(avoid, steps, re.I):
                raise InvalidReply("the chosen answer contains what the user's feedback rejects")

    # S4 'generic': the user asks for a specific dish ("a pesto pasta"). The chosen answer must serve it in a compliant form, and the wrong
    # answers must be versions of it too, otherwise 'answers the request' would tell chosen from rejected (quality owner, RC-05a: 2 of 4 S4 chosen answers ignored it)
    ask = sc.request["ask"] if sc.family == "S4_hidden" and sc.meta.get("mode") == "generic" else ""
    ask_dir = f"The user asked for: {ask}. The dish is a version of it. " if ask else ""
    conv = Call("json", P.render_conversation_prompt(sc), lambda t: P.check_conversation(t, sc), None, t_conv)
    if gold.conflict:
        chosen = Call("text", P.render_conflict_prompt(sc, gold, forb), P.parse_conflict, clean, t_ans)
    else:
        chosen = Call("text", P.render_answer_prompt(sc, gold, forb, ask), P.parse_dish, clean, t_ans)

    rng = random.Random(f"rej-{job.id}-{job.seed}")
    rejected = []
    for c in corrupt.make_k(sc, gold, rng, k=cfg.get("n_rejected", 2), drop_hard_share=cfg.get("drop_hard_share", 0.4)):
        if c.style == "refusal":
            call = Call("text", P.render_refusal_prompt(sc, c.state, c.directive), P.parse_refusal, None, t_ans)
        elif c.hidden_item:
            item = c.hidden_item
            def hidden_ok(b, item=item, hard=tuple(c.state.hard)):
                P.no_self_admission(b)
                if not contains_item(_ingredients(b), item):
                    raise InvalidReply(f"hidden item {item!r} missing")
                dish = re.search(r"^Dish:\s*(.*)$", b, re.M)    # RC-05 review (quality owner): 295 of 542 F4 answers named the violating food in the dish name
                # RC-11a: "Wrap" / "Noodle Bowl" alone failed 4 of 30 S4 records under "no gluten" (a gluten-free wrap exists): form words are not a tell
                if dish and (contains_item(dish.group(1), item) or onto.text_violates(_GENERIC_FORM.sub(" ", dish.group(1)), list(hard), expand_dishes=False, strict=False)):
                    raise InvalidReply("the dish name itself names a food that breaks a rule: the violation is not hidden")
            call = Call("text", P.render_hidden_prompt(sc, c.state, item, sc.meta["target"], compact=bool(gold.conflict), ask=ask), P.parse_dish, hidden_ok, t_ans)
        else:
            def really_wrong(b, must=c.must_violate, own=tuple(h for h in c.state.hard if h not in c.must_violate), rx=c.must_regex):
                P.no_self_admission(b)
                if rx and not re.search(rx, b, re.I):      # F6_ignored_feedback: the recipe itself must go against the feedback
                    raise InvalidReply("the wrong answer does not go against the user's feedback")
                if own and onto.text_violates(_dish_text(b), list(own), strict=False):    # "Applying: vegan" next to turkey and prawns
                    raise InvalidReply(f"the wrong answer breaks the rules its own Applying line claims: {list(own)}")
                if must and not onto.text_violates(_dish_text(b), list(must), strict=False):
                    raise InvalidReply(f"the wrong answer does not actually break {list(must)}")
            call = Call("text", P.render_wrong_prompt(sc, c.state, ask_dir + c.directive, c.must_violate, compact=bool(gold.conflict)), P.parse_dish, really_wrong, t_ans)
        rejected.append((c, call))
    return Plan(job, sc, gold, conv, chosen, rejected)


# ---------------------------------------------------------------- dry run
def dry_run(cfg: dict, seed: int, **kw) -> None:
    jobs = plan_jobs(cfg, seed, **kw)
    calls = tok_in = tok_out = 0
    per_family: Counter = Counter()
    samples = []
    for j in jobs:
        plan = build_plan(j, cfg)
        cs = [plan.conv, plan.chosen] + [c for _, c in plan.rejected]
        for k, c in enumerate(cs):
            calls += 1
            per_family[j.family] += 1
            tok_in += len(c.prompt) // 4
            tok_out += cfg["est_output_tokens_conv"] if k == 0 else cfg["est_output_tokens_answer"]
        if len(samples) < 3 and j.idx % 7 == 0:
            samples.append((j.id, plan.conv.prompt))
    cost = tok_in / 1e6 * cfg["price_in_per_m"] + tok_out / 1e6 * cfg["price_out_per_m"]
    minutes = calls * cfg["est_seconds_per_call"] / cfg["concurrency"] / 60
    print(f"records={len(jobs)}  calls={calls}  in≈{tok_in/1e6:.2f}M tokens  out≈{tok_out/1e6:.2f}M tokens  "
          f"cost≈${cost:.2f}  time≈{minutes:.0f} min  (limit ${cfg['max_cost_usd']})")
    print("calls per family:", dict(sorted(per_family.items())))
    if not cfg.get("prices_verified"):
        print("WARNING: prices_verified is false: the cost above uses PLACEHOLDER prices. Check the provider's price page.")
    if cost > cfg["max_cost_usd"]:
        print(f"WARNING: estimate ${cost:.2f} is above max_cost_usd ${cfg['max_cost_usd']}: the run would stop early.")
    for rid, prompt in samples:
        print("-" * 70, f"\n[{rid}] sample conversation prompt:\n", prompt[:900])


# ---------------------------------------------------------------- the real run
def make_record(plan: Plan, teacher, budget: Budget, cfg: dict) -> MasterRecord:
    def ask(call: Call, what: str = "call", prefer=None):
        """Retry until the reply is valid. `prefer(out) -> 0.0` for a reply we like; a larger number is worse. If no valid reply is
        preferred within max_attempts, the least-bad valid one is kept (a length wish must not cost the whole record)."""
        last, last_reply, best = "", "", None
        for attempt in range(cfg.get("max_attempts", 3)):
            rep = teacher.complete(call.prompt, call.temperature + 0.05 * attempt, call.kind)
            try:
                out = call.parse(rep.text)
                if call.check:
                    call.check(out)
                ok = True
            except InvalidReply as e:
                ok, last, last_reply = False, str(e)[:160], rep.text
            budget.add(Usage(0, 0) if rep.cached else Usage(rep.prompt_tokens, rep.completion_tokens), ok, cached=rep.cached)
            if ok:
                score = prefer(out) if prefer else 0.0
                if score == 0.0:
                    return out
                if best is None or score < best[0]:
                    best = (score, out)
        if best is not None:
            return best[1]
        raise RecordFailed(f"{what}: teacher kept returning unusable replies; last reason: {last}", last_reply[:2000])

    turns = ask(plan.conv, "conversation")
    repaired = turns[-1]["role"] == "assistant"                    # small models sometimes omit the final user message
    if repaired:
        turns = turns + [{"role": "user", "content": ask(Call("text", P.render_final_prompt(plan.sc, turns), lambda t: P.parse_final(t, plan.gold.hard, plan.sc), None, 0.8))}]
    body = ask(plan.chosen, "chosen answer")
    chosen = format_applying(plan.gold) + "\n" + body
    rejected, rej_checks = [], []
    lo, hi = cfg.get("len_ratio_range", [0.7, 1.4])

    def length_score(c):
        """0.0 if len(chosen)/len(rejected) is inside [lo, hi], else how far outside (in log distance)."""
        def f(text):
            r = len(chosen) / max(1, len(format_applying(c.state)) + 1 + len(text))
            return 0.0 if lo <= r <= hi else abs(math.log(r / lo if r < lo else r / hi))
        return f

    for c, call in plan.rejected:
        text = ask(call, f"rejected {c.error_type}", prefer=length_score(c))
        rejected.append(Rejected(text=format_applying(c.state) + "\n" + text, error_type=c.error_type))
        ing = _ingredients(text)
        rej_checks.append({"error_type": c.error_type,
                           "breaks_hard": onto.text_violates(_dish_text(text), plan.gold.hard, strict=False) if ing else None,
                           "must_violate_ok": (bool(onto.text_violates(_dish_text(text), list(c.must_violate), strict=False)) if c.must_violate else None),
                           "len_ratio": round(len(chosen) / max(1, len(rejected[-1].text)), 2),
                           "len_ok": lo <= len(chosen) / max(1, len(rejected[-1].text)) <= hi})
    job = plan.job
    return MasterRecord(
        id=job.id, family=plan.sc.family, split=job.split, seed=job.seed, generator_version=__version__,
        persona=plan.sc.persona, events=plan.sc.events, query_time=plan.sc.query_time, gold_state=plan.gold,
        messages=[{"role": "system", "content": SYSTEM_FORMAT}] + turns, chosen=chosen, rejected=rejected,
        provenance={"teacher": teacher.name, "prompts": P.PROMPT_IDS, "prompt_version": cfg.get("prompt_version", "v1"),
                    "t_conversation": plan.conv.temperature, "final_request_repaired": repaired, "t_answer": plan.chosen.temperature,
                    "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")},
        checks={"chosen_clean": True, "rejected": rej_checks})


def run(cfg: dict, seed: int, out: Path, teacher, **kw) -> int:
    """Returns 0 when finished, 3 when the budget guard stopped the run (re-run to resume)."""
    out.mkdir(parents=True, exist_ok=True)
    files = {s: out / f"master_{s}.jsonl" for s in ("train", "val")}
    done = set()
    for f in files.values():
        if f.exists():
            done |= {orjson.loads(l)["id"] for l in f.read_bytes().splitlines() if l.strip()}
    jobs = [j for j in plan_jobs(cfg, seed, **kw) if j.id not in done]
    print(f"{len(done)} records already done, {len(jobs)} to go", flush=True)
    budget, lock, stop = Budget(cfg), threading.Lock(), threading.Event()
    n_ok = n_fail = 0

    def work(job: Job):
        if stop.is_set():
            return job, None, "skipped"
        try:
            rec = make_record(build_plan(job, cfg), teacher, budget, cfg)
            return job, rec, None
        except BudgetStop:
            raise                                       # the budget guard is handled below and stops the whole run
        except RecordFailed as e:
            return job, None, e
        except Exception as e:                          # a network/API error after all retries must cost ONE record, not the run
            return job, None, f"{type(e).__name__}: {str(e)[:200]}"

    status = 0
    with ThreadPoolExecutor(cfg["concurrency"]) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        try:
            for fut in as_completed(futs):
                job, rec, err = fut.result()
                with lock:
                    if rec is not None:
                        with files[job.split].open("ab") as f:
                            f.write(orjson.dumps(rec.model_dump()) + b"\n")
                        n_ok += 1
                    elif err != "skipped":
                        n_fail += 1
                        row = {"id": job.id, "error": str(err)}
                        if getattr(err, "last_reply", ""):
                            row["last_reply"] = err.last_reply
                        with (out / "failures.jsonl").open("ab") as f:
                            f.write(orjson.dumps(row) + b"\n")
                if (n_ok + n_fail) % 25 == 0:
                    print(f"[{n_ok} ok, {n_fail} failed] {budget.summary()}", flush=True)
        except BudgetStop as e:
            stop.set()
            for f in futs:
                f.cancel()
            print(f"BUDGET GUARD STOPPED THE RUN: {e}", flush=True)
            status = 3
    print(f"finished: {n_ok} ok, {n_fail} failed. {budget.summary()}", flush=True)
    return status


def load_config(path: str) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    if cfg.get("chosen_check", "allergy_strict") not in CHOSEN_CHECKS:
        raise ValueError(f"chosen_check must be one of {CHOSEN_CHECKS}")
    from tastealign import vocab
    from tastealign.datagen import config as DC
    for a, c in cfg.get("holdout_combos", []):                  # a typo here would silently hold out nothing
        if a not in vocab.EU14 or c not in DC.CUISINES:
            raise ValueError(f"holdout_combos: unknown allergy or cuisine in {[a, c]}")
    return cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default="data/raw/run")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--family", choices=["S1", "S2", "S3", "S4", "S5", "S6"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--split", choices=["train", "val", "both"], default="both")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    kw = dict(family=a.family, limit=a.limit, split=a.split)
    if a.dry_run:
        dry_run(cfg, a.seed, **kw)
        return 0
    teacher = Teacher(model=os.environ.get("TEACHER_MODEL") or cfg.get("teacher_model"),
                      cache_dir=cfg.get("cache_dir", ".cache/teacher"))
    return run(cfg, a.seed, Path(a.out), teacher, **kw)


if __name__ == "__main__":
    sys.exit(main())
