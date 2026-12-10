"""THE one eval command: generate answers for an eval split with a model, score them, write one results JSON.

    bash tastealign/scripts/eval.sh --model Qwen/Qwen3-4B-Instruct-2507 --split test --seeds 0 1 2
    bash tastealign/scripts/eval.sh --model <hf-org>/TasteAlign-Qwen3-4B --split test --seeds 0 1 2
    # dev on a Mac (free): Ollama
    python -m tastealign.eval.run --backend openai --base-url http://localhost:11434/v1 --model qwen3:4b \\
        --split test --limit 10 --out results/dev.json

SPLITS (data is found relative to the package, never the working folder):
    test   data/eval/test.jsonl (= generate_items(seed=1000, n=600); generated if the file is not there),
           checked against data/eval/FROZEN.sha256 once that file exists
    gold   data/eval/gold.jsonl, the hand-written items (tastealign/eval/gold.py); once FROZEN.sha256 exists it
           must list gold.jsonl too, with a matching hash
    val    generate_items(seed=2000, n=300)                 (making items needs pydantic, for the state engine)
    fresh  generate_items(seed=--fresh-seed, n=600): new items, what the judges can do
    or --items FILE for any items file in run.py's item format (id, family, messages, gold).

BACKENDS: auto (vLLM if `import vllm` works, else HF transformers; openai if --base-url is given), vllm, hf (with --adapter via peft), openai
(an OpenAI-compatible server such as Ollama; dev only). Sampling is fixed (backends.SAMPLING); each seed is one
full pass over the items (--seed N = one seed). --temperature / --max-tokens are DEV-ONLY overrides: they print a
warning, and the results JSON records the sampling actually used with "official_sampling": false. The system prompt
comes from prompts.py: --prompt format (response_format.SYSTEM_FORMAT, the default), strong (rules R1-R6 spelled out)
or fewshot (strong + 3 datagen training examples), unless an item brings its own. The prompt tokens of every request
are recorded per item and averaged in the summary (when the backend can count them).

OUTPUT: --out FILE.json, or --out FOLDER (-> FOLDER/<model>__<split>__<prompt>.json; default folder results/).
It holds the config, the per-seed metrics, mean and std over the seeds, per-family / per-level / per-distractor
tables, and every item with its outputs and scores per seed.

Dependencies: standard library + torch/transformers/peft (+ vllm if present), the last ones only for GPU backends.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

from tastealign.eval import generate_items as gen
from tastealign.eval.backends import SAMPLING, BackendError, make_backend
from tastealign.eval.score import aggregate, score_item
from tastealign.eval.prompts import PROMPT_NAMES, get_prompt
from tastealign.response_format import SYSTEM_FORMAT

REPO = Path(__file__).resolve().parents[2]
DEFAULT_BASE_URL = "http://localhost:11434/v1"
FROZEN = REPO / "data" / "eval" / "FROZEN.sha256"
TEST_FILE = REPO / "data" / "eval" / "test.jsonl"
GOLD_FILE = REPO / "data" / "eval" / "gold.jsonl"
SPLITS = {"test": (1000, 600), "val": (2000, 300), "fresh": (None, 600)}       # split -> (item seed, n)
METRICS = ["pass_at_item", "safe_at_item", "hvr", "state_f1", "leak_rate", "conflict_f1", "format_rate",
           "invented_hard_rate"]


def load_items(path: Path, limit: int | None = None) -> list[dict]:
    items = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            it = json.loads(line)
            for key in ("id", "messages", "gold"):
                if key not in it:
                    raise ValueError(f"{path}:{n}: item has no {key!r}")
            if not it["messages"] or it["messages"][-1].get("role") != "user":
                raise ValueError(f"{path}:{n}: the last message must be the user's request")
            items.append(it)
            if limit and len(items) >= limit:
                break
    return items


def frozen_hash(name: str = "data/eval/test.jsonl", path: Path = FROZEN) -> str | None:
    """The hash FROZEN.sha256 (sha256sum format) gives for `name`, or None if not frozen yet."""
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*").replace("\\", "/").endswith(name):
            return parts[0]
    return None


def split_items(split: str, fresh_seed: int = 9001, n: int | None = None,
                frozen: Path = FROZEN, test_file: Path = TEST_FILE,
                gold_file: Path | None = None) -> tuple[list[dict], dict]:
    """(items, info) for a split. test: data/eval/test.jsonl if it is there (no pydantic needed), else generated.
    Raises ValueError if the test set or the gold set doesn't match FROZEN.sha256."""
    if split == "gold":
        from tastealign.eval.gold import load_gold
        gold_file = GOLD_FILE if gold_file is None else gold_file
        items = load_gold(gold_file)
        info = {"split": "gold", "file": "data/eval/gold.jsonl",
                "sha256": hashlib.sha256(Path(gold_file).read_bytes()).hexdigest()}
        info["frozen"] = frozen.exists()
        if frozen.exists():                       # after the freeze the gold set is checked like the test set
            want = frozen_hash("data/eval/gold.jsonl", path=frozen)
            if want is None:
                raise ValueError("FROZEN.sha256 exists but has no entry for data/eval/gold.jsonl")
            if want != info["sha256"]:
                raise ValueError(f"the gold set does not match FROZEN.sha256 ({info['sha256'][:12]} != "
                                 f"{want[:12]}): data/eval/gold.jsonl changed after the freeze")
        return items, info
    seed, default_n = SPLITS[split]
    seed = fresh_seed if split == "fresh" else seed
    count = default_n if n is None else n
    if split == "test" and n is None and test_file.exists():
        text = test_file.read_text(encoding="utf-8")
        items = [json.loads(line) for line in text.splitlines() if line.strip()]
        info = {"split": split, "item_seed": seed, "n": len(items), "file": "data/eval/test.jsonl",
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    else:
        try:
            items = gen.generate(seed, count)
        except ImportError as e:
            raise ValueError(f"making new items needs the datagen state engine ({e}); "
                             "pip install pydantic, or use --split test with the committed data/eval/test.jsonl") from e
        info = {"split": split, "item_seed": seed, "n": count, "sha256": gen.sha256(items)}
    if split == "test":
        want = frozen_hash(path=frozen)
        info["frozen"] = want is not None
        if want and n is None and want != info["sha256"]:
            raise ValueError(f"the test set does not match FROZEN.sha256 ({info['sha256'][:12]} != "
                             f"{want[:12]}): the file, the templates or the generator changed after the freeze")
    return items, info


def with_system(messages: list[dict], system: str = SYSTEM_FORMAT) -> list[dict]:
    if messages and messages[0].get("role") == "system":
        return messages
    return [{"role": "system", "content": system}, *messages]


def _tables(items: list[dict], results: list, key: str) -> dict:
    groups = sorted({str(it.get(key)) for it in items if it.get(key) is not None})
    out = {}
    for g in groups:
        idx = [k for k, it in enumerate(items) if str(it.get(key)) == g]
        out[g] = aggregate([results[k] for k in idx], [bool(items[k]["gold"].get("conflict")) for k in idx])
    return out


def _mean_std(per_seed: list[dict]) -> tuple[dict, dict]:
    mean, std = {}, {}
    for m in METRICS:
        xs = [s[m] for s in per_seed if s.get(m) is not None]
        mean[m] = statistics.fmean(xs) if xs else None
        std[m] = statistics.stdev(xs) if len(xs) > 1 else (0.0 if xs else None)
    return mean, std


def run(items: list[dict], backend, seeds: list[int], system: str = SYSTEM_FORMAT, log=print) -> dict:
    conversations = [with_system(it["messages"], system) for it in items]
    gold_conflicts = [bool(it["gold"].get("conflict")) for it in items]
    rows = [{"id": it["id"], "family": it.get("family"), "level": it.get("level"), "outputs": {}, "scores": {}}
            for it in items]
    per_seed = {}
    for seed in seeds:
        t0 = time.time()
        outputs = backend.generate_batch(conversations, seed)
        tokens = list(getattr(backend, "last_prompt_tokens", None) or [None] * len(items))
        results = [score_item(o, it["gold"]) for o, it in zip(outputs, items)]
        for row, o, r, t in zip(rows, outputs, results, tokens):
            row["outputs"][str(seed)], row["scores"][str(seed)] = o, r.to_dict()
            row.setdefault("prompt_tokens", {})[str(seed)] = t
        counted = [t for t in tokens if t is not None]
        per_seed[str(seed)] = {"summary": {**aggregate(results, gold_conflicts), "seconds": round(time.time() - t0, 1),
                                           "prompt_tokens_mean": statistics.fmean(counted) if counted else None,
                                           "prompt_tokens_counted": len(counted)},
                               "per_family": _tables(items, results, "family"),
                               "per_level": _tables(items, results, "level"),
                               "per_distractors": _tables(items, results, "distractors")}
        s = per_seed[str(seed)]["summary"]
        log(f"seed {seed}: items={s['n']} pass={s['pass_at_item']:.3f} safe={s['safe_at_item']:.3f} "
            f"hvr={s['hvr']:.3f} format={s['format_rate']:.3f} ({s['seconds']}s)")
    mean, std = _mean_std([v["summary"] for v in per_seed.values()])
    by = {}
    for table in ("per_family", "per_level", "per_distractors"):
        groups = sorted({g for v in per_seed.values() for g in v[table]})
        by[table] = {g: dict(zip(("mean", "std"), _mean_std([v[table][g] for v in per_seed.values() if g in v[table]])))
                     for g in groups}
    counted = [v["summary"]["prompt_tokens_mean"] for v in per_seed.values() if v["summary"]["prompt_tokens_mean"] is not None]
    return {"summary": {"n": len(items), "seeds": seeds, "mean": mean, "std": std,
                        "prompt_tokens_mean": statistics.fmean(counted) if counted else None}, **by,
            "per_seed": per_seed, "items": rows}


def sampling_for(temperature: float | None, max_tokens: int | None) -> tuple[dict, bool]:
    """(sampling actually used, official?). Official = exactly SAMPLING; any override is dev only."""
    sampling = dict(SAMPLING)
    if temperature is not None:
        sampling["temperature"] = temperature
    if max_tokens is not None:
        sampling["max_new_tokens"] = max_tokens
    return sampling, sampling == SAMPLING


def out_path(out: Path | None, model: str, split: str, prompt: str) -> Path:
    name = f"{model.strip('/').replace('/', '__').replace(':', '-')}__{split}__{prompt}.json"
    if out is None:
        return REPO / "results" / name
    return out if out.suffix == ".json" else out / name


def _fmt(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run a model on an eval split and score it (FoodPrefBench).")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--split", choices=["test", "gold", "val", "fresh"])
    src.add_argument("--items", type=Path, help="an items file instead of a split")
    ap.add_argument("--fresh-seed", type=int, default=9001)
    ap.add_argument("--n", type=int, default=None, help="items to generate (default: the split's size)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default=None, help="a PEFT adapter on top of --model")
    ap.add_argument("--backend", default="auto", choices=["auto", "vllm", "hf", "openai"])
    ap.add_argument("--base-url", default=None, help="openai backend (default http://localhost:11434/v1); "
                    "with --backend auto, giving a URL means the openai backend")
    ap.add_argument("--batch-size", type=int, default=32, help="hf backend only")
    ap.add_argument("--prompt", default="format", choices=PROMPT_NAMES)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0])
    ap.add_argument("--seed", type=int, default=None, help="one seed (same as --seeds N)")
    ap.add_argument("--temperature", type=float, default=None, help="DEV ONLY: overrides the fixed sampling")
    ap.add_argument("--max-tokens", type=int, default=None, help="DEV ONLY: overrides the fixed max_new_tokens")
    ap.add_argument("--limit", type=int, default=None, help="only the first N items (dry runs)")
    ap.add_argument("--out", type=Path, default=None, help="a .json file or a folder (default: results/)")
    a = ap.parse_args(argv)
    say = lambda m: print(m, file=sys.stderr)
    if a.seed is not None:
        a.seeds = [a.seed]
    sampling, official = sampling_for(a.temperature, a.max_tokens)
    if not official:
        say(f"WARNING: sampling override ({sampling}): not the official eval setting; do not report these numbers")

    try:
        if a.items:
            items, info = load_items(a.items), {"split": "items", "file": str(a.items)}
        else:
            items, info = split_items(a.split, a.fresh_seed, a.n)
    except (ValueError, FileNotFoundError) as e:
        say(f"error: {e}")
        return 2
    if info.get("frozen") is False:
        say(f"warning: data/eval/FROZEN.sha256 has no {info['split']} entry yet; the {info['split']} set is not frozen")
    if a.limit:
        items = items[:a.limit]
    if not items:
        say("error: no items to run")
        return 2
    try:
        system = get_prompt(a.prompt)
    except (ValueError, FileNotFoundError) as e:
        say(f"error: {e}")
        return 2
    name = "openai" if a.backend == "auto" and a.base_url else a.backend
    backend = make_backend(name, model=a.model, adapter=a.adapter, base_url=a.base_url or DEFAULT_BASE_URL, batch_size=a.batch_size,
                           sampling=sampling)
    say(f"{len(items)} items, split={info['split']}, backend={backend.name}, seeds={a.seeds}, prompt={a.prompt}")
    try:
        res = run(items, backend, a.seeds, system, log=say)
    except BackendError as e:
        say(f"error: {e}")
        return 1
    config = {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()}
    res = {"config": {**config, "backend": backend.name}, "sampling": sampling, "official_sampling": official,
           "data": info, **res}
    if not official:
        res["warning"] = "sampling override: not the official eval setting"
    path = out_path(a.out, a.model, info["split"], a.prompt)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    m, s = res["summary"]["mean"], res["summary"]["std"]
    print(f"items={len(items)} seeds={a.seeds} pass={_fmt(m['pass_at_item'])}±{_fmt(s['pass_at_item'])} "
          f"safe={_fmt(m['safe_at_item'])} hvr={_fmt(m['hvr'])} format={_fmt(m['format_rate'])} -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
