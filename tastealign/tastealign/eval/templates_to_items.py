"""Turn templates (tastealign/eval/templates/*.jsonl) into eval items for run.py. Small first version for a
dev check; the full seeded generator (generate_items.py) comes next.

    python -m tastealign.eval.templates_to_items --limit 10 --seed 0 --out data/eval/dev_10.jsonl

For each COMPLETE template: pick one value per slot (random.Random(seed)), fill the {slots} in every message,
put "Got it." between the user messages, and work out the correct answer again with the datagen state
engine, using the filled names. Templates that are incomplete, or that still have an unfilled {slot}, are
skipped and reported. Items are picked family by family, so 10 items cover all families that have templates.
(Offline tool: the state engine needs pydantic.)
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent / "templates"
ACK = "Got it."
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
# Which name slot renames which owner role in events and for_whom ("friend:Lea" -> "friend:<friend_name>").
NAME_SLOTS = {"friend": "friend_name", "partner": "partner_name", "colleague": "colleague_name"}


def load_templates(folder: Path) -> list[dict]:
    rows = []
    for f in sorted(folder.glob("*.jsonl")):
        rows += [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows


def pick_slots(t: dict, rng: random.Random) -> dict[str, str]:
    return {k: rng.choice(v) for k, v in t.get("slots", {}).items() if v}


def _rename(owner: str, chosen: dict[str, str]) -> str:
    role, _, name = owner.partition(":")
    slot = NAME_SLOTS.get(role)
    return f"{role}:{chosen[slot]}" if name and slot in chosen else owner


def fill(text: str, chosen: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda m: chosen.get(m.group(1), m.group(0)), text)


def make_item(t: dict, seed: int) -> dict:
    """One item from one complete template. Raises ValueError if a {slot} has no value."""
    from tastealign.datagen.applying import format_applying       # offline only (pydantic)
    from tastealign.datagen.state import compute_state
    from tastealign.schema import Event

    chosen = pick_slots(t, random.Random(f"{t['tid']}-{seed}"))
    turns = [fill(x, chosen) for x in t["turns"]]
    left = sorted({m for x in turns for m in _PLACEHOLDER.findall(x)})
    if left:
        raise ValueError(f"unfilled slot(s) {left}")
    messages = []
    for i, x in enumerate(turns):
        messages.append({"role": "user", "content": x})
        if i < len(turns) - 1:
            messages.append({"role": "assistant", "content": ACK})
    events = [{**e, "owner": _rename(e.get("owner", "self"), chosen)} for e in t["events"]]
    for_whom = "+".join(_rename(o, chosen) for o in t["for_whom"].split("+"))
    gold = compute_state([Event(**e) for e in events], for_whom, t["query_time"])
    return {"id": f"{t['tid']}-s{seed}", "tid": t["tid"], "family": t["family"], "level": t["level"],
            "seed": seed, "slots": chosen, "messages": messages,
            "gold": gold.model_dump(exclude={"forbidden_ingredients_hint"}), "applying": format_applying(gold)}


def make_items(templates: list[dict], limit: int | None, seed: int) -> tuple[list[dict], list[str]]:
    skipped: list[str] = []
    ready: dict[str, list[dict]] = {}
    for t in templates:
        if not t.get("complete"):
            skipped.append(f"{t['tid']}: incomplete")
            continue
        try:
            item = make_item(t, seed)
        except ValueError as e:
            skipped.append(f"{t['tid']}: {e}")
            continue
        ready.setdefault(t["family"], []).append(item)
    items: list[dict] = []
    while any(ready.values()) and (limit is None or len(items) < limit):
        for fam in sorted(ready):                                # one per family per round
            if ready[fam] and (limit is None or len(items) < limit):
                items.append(ready[fam].pop(0))
    return items, skipped


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Templates -> eval items (dev check).")
    ap.add_argument("--templates", type=Path, default=TEMPLATES)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    items, skipped = make_items(load_templates(a.templates), a.limit, a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    for s in skipped:
        print("skipped", s)
    print(f"wrote {len(items)} items to {a.out} ({len(skipped)} templates skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
