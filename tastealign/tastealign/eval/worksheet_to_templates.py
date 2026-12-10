"""Turn docs/eval/templates_worksheet.md into tastealign/eval/templates/<family>.jsonl.

    python -m tastealign.eval.worksheet_to_templates                  # complete situations only
    python -m tastealign.eval.worksheet_to_templates --allow-incomplete --out /tmp/preview

The worksheet is only READ. Messages come from the worksheet; events come from situations.py; the correct
answer is recomputed with the datagen state engine and must equal the one printed in the worksheet.
(This is an offline tool: the state engine needs pydantic. The scorer itself is standard library only.)

TEMPLATE FORMAT: one JSON object per line, one file per family (S1_ownership.jsonl ... S6_implicit_control.jsonl)
    tid          "S1-3"
    family       "S1_ownership"
    level        "easy" | "medium" | "hard"
    distractors  number of off-topic user messages
    people       number of people the meal is for
    holdout      held-out combination it uses (from the datagen held-out list), or null
    for_whom     "self" | "self+partner:Lea+friend:Jonas" ...   (names are slots, see `slots`)
    query_time   "today" | "this_week" | "next_week" | "event"
    events       list of tastealign.schema.Event dicts; `t` = index into `turns` where it is said
    turns        the user messages in order, with {slot} placeholders; the last one is the request
    slots        {"friend_name": ["Jonas"], "allergen_phrase": [], ...}  value(s) from the worksheet; [] = generator picks
    fixed_slots  slots that must keep their value (held-out combinations)
    gold         the correct state: for_whom, hard, soft, must_not_apply, relaxed, conflict
    applying     the correct Applying line
    trap         one sentence: what a careless model gets wrong
    complete     true when every turn has a message
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from tastealign.eval.situations import SITUATIONS

REPO = Path(__file__).resolve().parents[2]
WORKSHEET = REPO / "docs" / "eval" / "templates_worksheet.md"
OUT_DIR = Path(__file__).resolve().parent / "templates"
FAMILIES = {"S1": "S1_ownership", "S2": "S2_temporal", "S3": "S3_update", "S4": "S4_hidden",
            "S5": "S5_conflict", "S6": "S6_implicit_control"}

_SECTION = re.compile(r"^## (S[1-6]-\d+) ·", re.M)
_TURN = re.compile(r"^(\d+)\. _\((?P<hint>.*?)\)_[ \t]*(?P<rest>.*)$")
_SLOT = re.compile(r"`\{(?P<name>\w+)\}(?:=(?P<val>[^`]*?))?(?: x\d+)?`")
_APPLYING = re.compile(r"^- Applying line: `(?P<line>[^`]*)`", re.M)


def parse_worksheet(text: str) -> dict[str, dict]:
    """{tid: {"turns": [(hint, message)], "slots": {...}, "fixed": [...], "applying": "..."}}."""
    out: dict[str, dict] = {}
    starts = [(m.group(1), m.start()) for m in _SECTION.finditer(text)]
    for i, (tid, pos) in enumerate(starts):
        chunk = text[pos: starts[i + 1][1] if i + 1 < len(starts) else len(text)]
        slots, fixed = {}, []
        slot_line = next((l for l in chunk.splitlines() if l.startswith("**Slots:**")), "")
        for m in _SLOT.finditer(slot_line):
            name, val = m["name"], (m["val"] or "").strip()
            if val.endswith("(fixed)"):
                val = val[: -len("(fixed)")].strip()
                fixed.append(name)
            if name != "distractor":
                slots[name] = [val] if val else []
        turns: list[list[str]] = []
        msg_part = chunk.split("**User messages**", 1)[-1]
        for line in msg_part.splitlines():
            m = _TURN.match(line)
            if m:
                turns.append([m["hint"], m["rest"].strip()])
            elif turns and line.strip():
                turns[-1][1] = (turns[-1][1] + " " + line.strip()).strip()
        am = _APPLYING.search(chunk)
        out[tid] = {"turns": turns, "slots": slots, "fixed": fixed, "applying": am["line"] if am else None}
    return out


def _place_events(events: list[dict], hints: list[str]) -> list[dict]:
    """Set each event's `t` to the turn where the worksheet says it is stated (in order);
    a conflict request is said in the final turn."""
    key_turns = [i for i, h in enumerate(hints) if h.startswith("states:")]
    said = [e for e in events if e["kind"] != "conflict_request"]
    if said and len(said) != len(key_turns):
        raise ValueError(f"{len(said)} events but {len(key_turns)} 'states:' turns")
    placed = []
    for e, t in zip(sorted(said, key=lambda e: e["t"]), key_turns):
        placed.append({**e, "t": t})
    placed += [{**e, "t": len(hints) - 1} for e in events if e["kind"] == "conflict_request"]
    return placed


def build_template(tid: str, ws: dict) -> dict:
    from tastealign.datagen.applying import format_applying       # offline only (pydantic)
    from tastealign.datagen.state import compute_state
    from tastealign.schema import Event

    s = SITUATIONS[tid]
    hints = [h for h, _ in ws["turns"]]
    events = _place_events(s["events"], hints)
    gold = compute_state([Event(**e) for e in events], s["for_whom"], s["query_time"])
    applying = format_applying(gold)
    if ws["applying"] and ws["applying"] != applying:
        raise ValueError(f"{tid}: worksheet says {ws['applying']!r} but the state engine gives {applying!r}")
    turns = [msg for _, msg in ws["turns"]]
    return {
        "tid": tid, "family": FAMILIES[tid[:2]], "level": s["level"], "distractors": s["distractors"],
        "people": len(s["for_whom"].split("+")), "holdout": s["holdout"],
        "for_whom": s["for_whom"], "query_time": s["query_time"], "events": events,
        "turns": turns, "slots": ws["slots"], "fixed_slots": ws["fixed"],
        "gold": gold.model_dump(exclude={"forbidden_ingredients_hint"}), "applying": applying,
        "trap": s["trap"], "complete": bool(turns) and all(turns),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--worksheet", type=Path, default=WORKSHEET)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--allow-incomplete", action="store_true", help="also write situations with empty messages")
    a = ap.parse_args(argv)

    ws = parse_worksheet(a.worksheet.read_text(encoding="utf-8"))
    missing = sorted(set(SITUATIONS) - set(ws))
    if missing:
        raise SystemExit(f"situations missing from the worksheet: {missing}")
    by_family: dict[str, list[dict]] = {}
    report = []
    for tid in SITUATIONS:
        t = build_template(tid, ws[tid])
        filled = sum(bool(x) for x in t["turns"])
        report.append(f"{tid:5} {t['level']:6} messages {filled:2}/{len(t['turns']):2}  {'complete' if t['complete'] else 'incomplete'}")
        if t["complete"] or a.allow_incomplete:
            by_family.setdefault(t["family"], []).append(t)
    a.out.mkdir(parents=True, exist_ok=True)
    for fam, items in by_family.items():
        with open(a.out / f"{fam}.jsonl", "w", encoding="utf-8") as f:
            for t in items:
                f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print("\n".join(report))
    n_done = sum(r.endswith(" complete") for r in report)
    print(f"\n{n_done}/{len(report)} complete; wrote {sum(map(len, by_family.values()))} templates to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
