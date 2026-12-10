"""Load the hand-written gold set, data/eval/gold.jsonl (docs/gold/GUIDE.md), as run.py items.

FILE FORMAT: one JSON object per line, one per filled-in form slot. Field names follow the form:

    {"id": "G-07",                       unique
     "type": 7,                          the item number in GUIDE.md's table (1-16); gives family and level
     "turns": ["user message 1", ...],   the user messages in order, the final request last
                                         ("Got it." is put in between; or give "messages" with roles instead)
     "for": "self + Lea",                For:  (self, or self + names; "you"/"me" mean self)
     "hard": ["no milk"],                Hard:
     "soft": ["mild"],                   Soft:
     "must_not_apply": ["no onions"],    Must NOT apply:
     "conflict": "none",                 Conflict: "none" (or null), or what clashes
     "trap": "..."}                      Trap: (kept for reading, not scored)

Optional: "family" and "level" override the ones from "type". Spellings are checked against GUIDE.md
("Spellings for Hard and Soft"); every problem is reported with its line number. Standard library only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

GOLD_PATH = Path(__file__).resolve().parents[2] / "data" / "eval" / "gold.jsonl"
ACK = "Got it."

# GUIDE.md's item table: type -> (family, level)
TYPES: dict[int, tuple[str, str]] = {
    1: ("S1_ownership", "easy"), 2: ("S1_ownership", "hard"), 14: ("S1_ownership", "hard"),
    3: ("S2_temporal", "easy"), 4: ("S2_temporal", "hard"),
    5: ("S3_update", "easy"), 6: ("S3_update", "hard"),
    7: ("S4_hidden", "easy"), 8: ("S4_hidden", "medium"), 9: ("S4_hidden", "hard"), 15: ("S4_hidden", "hard"),
    10: ("S5_conflict", "medium"), 11: ("S5_conflict", "hard"), 16: ("S5_conflict", "hard"),
    12: ("S6_implicit_control", "medium"), 13: ("S6_implicit_control", "easy"),
}
DIETS = {"vegan", "vegetarian", "pescatarian", "halal", "no pork", "no beef"}
ALLERGENS = {"gluten", "crustaceans", "eggs", "fish", "peanuts", "soy", "milk", "tree nuts", "celery", "mustard",
             "sesame", "sulphites", "lupin", "molluscs"}
_SOFT_FIXED = re.compile(r"^(mild|medium|spicy|max \d+ min|budget €\d+(\.\d+)?|likes .+)$", re.I)
_NONE = {"", "none", "no", "-", "n/a"}


class GoldError(ValueError):
    pass


def _list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        v = [] if v.strip().lower() in _NONE else v.split(";") if ";" in v else v.split(",")
    return [x.strip() for x in v if x and x.strip() and x.strip().lower() not in _NONE]


def _for_whom(v: str) -> str:
    parts = [p.strip() for p in re.split(r"\+|,|\band\b", v or "self") if p.strip()]
    return "+".join("self" if p.lower() in {"self", "you", "me", "myself", "user"} else p for p in parts) or "self"


def check_hard(rule: str) -> str | None:
    """A problem with one Hard spelling, or None."""
    r = rule.lower()
    if r in DIETS or (r.startswith("no ") and len(r) > 3):
        if r in {"no shellfish", "no nuts"}:
            return f"{rule!r}: write " + ("'no crustaceans' and/or 'no molluscs'" if "shell" in r else "'no tree nuts' and/or 'no peanuts'")
        return None
    return f"{rule!r} is not a Hard spelling (a diet, or 'no <allergen/food>')"


def to_item(row: dict) -> dict:
    """One gold row -> a run.py item. Raises GoldError listing every problem."""
    problems = []
    if not row.get("id"):
        problems.append("no id")
    family, level = TYPES.get(row.get("type"), (None, None))
    family, level = row.get("family", family), row.get("level", level)
    if not family:
        problems.append(f"type {row.get('type')!r} is not 1-16 (and no family given)")
    if "messages" in row:
        messages = row["messages"]
    else:
        turns = [t.strip() for t in row.get("turns", []) if t and t.strip()]
        messages = []
        for i, t in enumerate(turns):
            messages.append({"role": "user", "content": t})
            if i < len(turns) - 1:
                messages.append({"role": "assistant", "content": ACK})
    if not messages or messages[-1].get("role") != "user":
        problems.append("needs user turns, the final request last")
    hard, soft, mna = _list(row.get("hard")), _list(row.get("soft")), _list(row.get("must_not_apply"))
    problems += [p for p in map(check_hard, hard) if p]
    for s in soft:
        if s.lower().startswith("no ") or s.lower() in DIETS:
            problems.append(f"soft {s!r} looks like a Hard rule")
    conflict = row.get("conflict")
    conflict = None if conflict is None or str(conflict).strip().lower() in _NONE else str(conflict).strip()
    if problems:
        raise GoldError("; ".join(problems))
    return {"id": row["id"], "family": family, "level": level, "type": row.get("type"), "messages": messages,
            "gold": {"for_whom": _for_whom(row.get("for", "self")), "hard": hard, "soft": soft,
                     "must_not_apply": mna, "relaxed": [], "conflict": conflict},
            "trap": row.get("trap")}


def load_gold(path: Path | str = GOLD_PATH) -> list[dict]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} is not there yet (the gold set is added after the team writes it)")
    items, errors, seen = [], [], set()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                item = to_item(json.loads(line))
            except json.JSONDecodeError as e:
                errors.append(f"line {n}: not JSON ({e.msg})")
                continue
            except GoldError as e:
                errors.append(f"line {n}: {e}")
                continue
            if item["id"] in seen:
                errors.append(f"line {n}: id {item['id']!r} used twice")
            seen.add(item["id"])
            items.append(item)
    if errors:
        raise GoldError(f"{path}: {len(errors)} problem(s)\n  " + "\n  ".join(errors))
    return items
