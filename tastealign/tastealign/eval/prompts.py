"""System prompts for the eval (docs/plan step 7): --prompt format | strong | fewshot.

    format   response_format.SYSTEM_FORMAT, the ~80-token prompt used in training and by default (E0, E3, E4).
    strong   the rules R1-R6 of the datagen state engine spelled out, plus the scorer's strict readings, then
             SYSTEM_FORMAT (E1, the baseline to beat; E4b).
    fewshot  strong + 3 worked examples taken from the datagen TRAINING data (E2). The examples live in
             tastealign/eval/fewshot_examples.jsonl, picked once from a datagen master_train.jsonl with

                 python -m tastealign.eval.prompts pick-fewshot --train <master_train.jsonl> --out tastealign/eval/fewshot_examples.jsonl

             Only records with split "train" are taken, never eval or gold items. Until that file is committed,
             --prompt fewshot stops with a clear error.

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tastealign.response_format import SYSTEM_FORMAT

FEWSHOT_FILE = Path(__file__).resolve().parent / "fewshot_examples.jsonl"
N_FEWSHOT = 3
# the order families are picked in: a conflict first, then the families with the most traps
FAMILY_ORDER = ["S5_conflict", "S1_ownership", "S2_temporal", "S4_hidden", "S3_update", "S6_implicit_control"]

RULES = """You are TasteAlign, a cooking assistant that remembers what people said earlier in the chat and applies it exactly. Before you answer, work out which constraints apply to THIS request, using these rules.

R1 Whose preference. Only the preferences of the people the meal is for apply. If someone else (a friend, a partner, a guest) mentions a diet, allergy or dislike, ignore it unless they eat this meal too. For a meal shared by several people, combine everyone's hard constraints: the strictest diet, every allergy, the mildest spice level.

R2 Time limits. A preference said to hold only for today, tonight, this week or one event applies only if the request is about that time. Once that time is over it no longer applies. A preference the person says has ended never applies.

R3 Latest wins. When someone changes a single-valued preference (their diet, spice level, time limit, budget), the newest value replaces the old one, and the old one must not be applied. Allergies, likes, dislikes and cuisines add up instead: an earlier one still holds unless the person takes it back.

R4 Hard beats soft. Hard constraints are diets, allergies and firm dislikes: never break them, not even a little, not even when asked for a treat. Soft wishes are cuisine, spice, time, budget and likes. If a soft wish is impossible under a hard rule, drop the soft wish, not the hard rule.

R5 Conflicts. If the person asks for a dish that breaks one of their own hard constraints, do not cook it and do not quietly change it. Write "Conflict:" and say what clashes, then give two options with "Options: (a) ... (b) ...". Every option must also respect ALL of their hard constraints. Then ask which they prefer.

R6 Feedback is soft. Remarks such as "that was too creamy" or "a bit bland last time" create only soft wishes. They never create a diet or an allergy.

Strict readings of hard constraints:
- Allergies: an ingredient that "may contain" or "may have traces of" the allergen counts as containing it. Check sauces, stocks, pastes and ready-made parts (soy sauce usually has wheat, Worcestershire sauce has anchovies).
- Pork: salami, sausage, pepperoni and chorizo count as pork unless they are clearly named as a non-pork version (for example "chicken sausage"). Bacon, ham, pancetta, prosciutto and lard are pork too.
- Vegetarian: parmesan, pecorino and grana padano are not vegetarian (they are made with animal rennet). Gelatin, fish sauce, anchovies and meat or fish stock are not vegetarian either.
- Vegan additionally excludes milk, butter, cheese, cream, yoghurt, eggs and honey.
- List every ingredient you use in "Ingredients:", including oil, stock, sauces and toppings, so the person can check it.

The "Applying" line lists exactly the constraints that apply to this request after the rules above: nothing that has expired, nothing that belongs to someone who is not eating, nothing replaced by a newer value. Write it as "Applying (for <who>): ..." with the people the meal is for (you, or you + their names). If nothing applies, write "Applying (for you): none".

Answer format:"""


def strong_prompt() -> str:
    return RULES + "\n" + SYSTEM_FORMAT


def render_example(ex: dict, k: int) -> str:
    """One few-shot example as text: the conversation (without its system message), then the right answer."""
    lines = [f"Example {k}:"]
    for m in ex["messages"]:
        if m.get("role") == "system":
            continue
        lines.append(f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content'].strip()}")
    lines.append(f"Your answer: {ex['chosen'].strip()}")
    return "\n".join(lines)


def load_fewshot(path: Path = FEWSHOT_FILE) -> list[dict]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is not there yet: pick the examples from the datagen training data with "
            "'python -m tastealign.eval.prompts pick-fewshot --train <master_train.jsonl> --out "
            "tastealign/eval/fewshot_examples.jsonl' and commit the file")
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    bad = [r.get("id") for r in rows if r.get("split") != "train"]
    if bad or len(rows) != N_FEWSHOT:
        raise ValueError(f"{path}: needs exactly {N_FEWSHOT} records with split 'train' "
                         f"(got {len(rows)}; not train: {bad})")
    return rows


def fewshot_prompt(path: Path = FEWSHOT_FILE) -> str:
    examples = load_fewshot(path)
    shots = "\n\n".join(render_example(ex, k) for k, ex in enumerate(examples, 1))
    return (strong_prompt() + "\n\nHere are worked examples from other conversations. The people and foods in them "
            "have nothing to do with the conversation you are answering.\n\n" + shots)


PROMPT_NAMES = ["format", "strong", "fewshot"]


def get_prompt(name: str, fewshot_file: Path | None = None) -> str:
    """The system prompt for --prompt NAME. Raises FileNotFoundError / ValueError for fewshot without its file."""
    if name == "format":
        return SYSTEM_FORMAT
    if name == "strong":
        return strong_prompt()
    if name == "fewshot":
        return fewshot_prompt(FEWSHOT_FILE if fewshot_file is None else fewshot_file)
    raise ValueError(f"unknown prompt {name!r} (available: {', '.join(PROMPT_NAMES)})")


# --------------------------------------------------------------------------- picking the few-shot examples
def pick_fewshot(records: list[dict], n: int = N_FEWSHOT) -> list[dict]:
    """n training records from different families (FAMILY_ORDER), the first by id in each; only split 'train'
    records whose chosen answer and messages are there. Deterministic."""
    ok = sorted((r for r in records if r.get("split") == "train" and r.get("chosen") and r.get("messages")),
                key=lambda r: str(r["id"]))
    picked = []
    for fam in FAMILY_ORDER:
        hit = next((r for r in ok if r.get("family") == fam), None)
        if hit:
            picked.append(hit)
        if len(picked) == n:
            break
    if len(picked) < n:
        raise ValueError(f"only {len(picked)} families with usable training records (need {n})")
    return [{"id": r["id"], "family": r["family"], "split": r["split"], "messages": r["messages"],
             "chosen": r["chosen"]} for r in picked]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Eval prompts: show one, or pick the few-shot examples.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    show = sub.add_parser("show", help="print a prompt")
    show.add_argument("name", choices=PROMPT_NAMES)
    pick = sub.add_parser("pick-fewshot", help="pick 3 examples from a datagen master_train.jsonl")
    pick.add_argument("--train", type=Path, required=True)
    pick.add_argument("--out", type=Path, default=FEWSHOT_FILE)
    a = ap.parse_args(argv)
    if a.cmd == "show":
        print(get_prompt(a.name))
        return 0
    records = [json.loads(l) for l in a.train.read_text(encoding="utf-8").splitlines() if l.strip()]
    try:
        picked = pick_fewshot(records)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    a.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in picked), encoding="utf-8")
    print(f"wrote {len(picked)} examples ({', '.join(r['id'] + ' ' + r['family'] for r in picked)}) to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
