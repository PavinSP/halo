"""The seeded FoodPrefBench generator: hand-written templates (tastealign/eval/templates/) -> eval items.

    python -m tastealign.eval.generate_items --seed 1000 --n 600 --out data/eval/test.jsonl    # our test set
    python -m tastealign.eval.generate_items --seed 9001 --n 600 --out /tmp/fresh.jsonl         # fresh items

The same seed and n always give the same file, byte for byte. A new seed gives new items.

HOW AN ITEM IS MADE (item i of n):
  * template: the complete templates go round-robin over the families (S1-1, S2-1, ..., S6-1, S1-2, ...),
    so every family gets the same share and any first k items are balanced.
  * food slots (FOOD_SLOTS: allergen, diet, cuisine, dislike, like, spice, dish) take a value from vocab or the
    knowledge tables, but only when the slot is in a message, is not in the template's fixed_slots, and its
    template value is not also written out in a message (then the message explains it, so it stays locked).
    The template's events are rebuilt with the chosen values and the correct answer and the Applying line are
    recomputed with the datagen state engine. A choice is kept only if (see `keeps_the_trap`):
      - the answer has the template's shape: as many hard / soft / must-not-apply / relaxed entries, and a
        conflict exactly when the template has one (so a requested dish still breaks a hard rule);
      - a template without a held-out part gets none: no held-out (allergy, cuisine) pair anywhere in its events;
        a template with one keeps exactly its own;
      - hidden-ingredient templates (S4) that ask for a kind of dish (DISH_KINDS: "a lentil dish", "a soup", "a
        noodle dish", ...): a dish of that kind from the chosen cuisine in knowledge/data/dishes.csv still breaks
        a hard rule through an ingredient its name doesn't show (dal tadka: ghee; miso soup: dashi).
    All allowed value combinations of a template are worked out once; each item picks one of them.
  * names: every name slot ({friend_name}, {partner_name}, {colleague_name}) gets a different name from NAMES.
  * extra off-topic turns: 0-3 lines from DISTRACTORS at random places before the final request (never right
    before a turn that continues the previous one), at most MAX_DISTRACTORS off-topic turns in total.
  * the random choices come from random.Random(f"{seed}:{i}"). An item whose messages repeat an earlier one is
    drawn again.

Needs the datagen state engine (pydantic). run.py reads the committed data/eval/test.jsonl, so judging the
frozen test set needs no pydantic; new items (fresh, val) do.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import random
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from tastealign import vocab
from tastealign.eval.heldout import HELDOUT_COMBOS, describe
from tastealign.eval.templates_to_items import ACK, NAME_SLOTS, TEMPLATES, _PLACEHOLDER, load_templates

MAX_DISTRACTORS = 6          # off-topic turns in one item, the template's own included (plan: 0-6)
MAX_EXTRA = 3                # extra off-topic turns the generator adds to one item
MAX_REDRAWS = 50
KNOWLEDGE = Path(__file__).resolve().parents[1] / "knowledge" / "data"

# Made-up first names for the name slots (no team member's name).
NAMES = [
    "Lea", "Arjun", "Jonas", "Mehmet", "Priya", "Tom", "Noor", "Kenji", "Lina", "Mateo", "Amara", "Yusuf",
    "Sofia", "Ravi", "Elif", "Jan", "Mia", "Omar", "Hana", "Luca", "Zara", "Felix", "Aisha", "Diego",
    "Ines", "Kofi", "Nils", "Leyla", "Theo", "Anika", "Emre", "Clara", "Dev", "Finn", "Yara", "Ben",
]

# Off-topic turns: no food, drink, kitchen, diet, time word or person in them (a test checks this).
DISTRACTORS = [
    "my laptop died halfway through an assignment, great",
    "the wifi in this flat is so slow",
    "finally finished that series everyone kept talking about",
    "it's been raining nonstop here",
    "my calendar app keeps crashing",
    "the train was late, as usual",
    "I need to renew my passport at some point",
    "just booked a dentist appointment, not looking forward to it",
    "the parcel still hasn't arrived",
    "I keep forgetting my umbrella",
    "the washing machine is making weird noises",
    "I spent ages looking for my charger",
    "I signed up for a yoga class, wish me luck",
    "the ATM ate my card, unbelievable",
    "just got back from a run, exhausted",
    "my sunglasses are all scratched",
    "haha sorry, the cat just walked across the keyboard",
    "I can never find matching socks",
    "my presentation went better than I expected",
    "I lost my favourite pen",
    "work has been chaotic",
    "I fell asleep on the sofa again",
    "thinking of repainting my room green",
    "the printer at uni jammed twice",
    "we had a fire drill at work, so annoying",
    "my shoes got soaked on the way home",
    "been trying to read more, it's going slowly",
    "the printer at home is out of ink",
    "my football team lost again, unbelievable",
    "I finally cleaned my desk",
]

# A turn that starts like this continues the one before ("Actually, forget that."): no off-topic turn goes in between.
_FOLLOWS_ON = re.compile(r"\s*(actually|but|and|or|wait|scratch that|no wait)\b", re.I)
_ARTICLE = re.compile(r"\b([Aa]) \{(\w+)\}")


# --------------------------------------------------------------------------- value lists
def _csv(name: str) -> list[dict]:
    with open(KNOWLEDGE / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=None)
def food_values() -> dict[str, list]:
    """slot -> the values it may take (vocab lists and knowledge tables)."""
    ing = _csv("ingredients.csv")
    plain = lambda r: r["allergens"] == "" and r["hidden"] == "0"
    return {
        "allergen_phrase": list(vocab.EU14),
        "diet_phrase": list(vocab.DIETS),
        "cuisine_wish": list(vocab.CUISINES),
        "spice_phrase": list(vocab.SPICE),
        "dislike": sorted(r["ingredient"] for r in ing if r["category"] == "vegetable" and r["vegan"] == "1" and plain(r)),
        "like": sorted(r["ingredient"] for r in ing if r["category"] in ("meat", "fish", "seafood") and plain(r)),
        "dish_request": sorted(r["dish"] for r in _csv("dishes.csv")),
    }


# slot -> (Pref field or "request", scalar?)
FOOD_SLOTS = {"allergen_phrase": ("allergies", False), "diet_phrase": ("diet", True), "cuisine_wish": ("cuisine", False),
              "spice_phrase": ("spice", True), "dislike": ("dislikes", False), "like": ("likes", False),
              "dish_request": ("request", False)}
# How an allergen reads before "allergy": "a peanut allergy".
_SINGULAR = {"peanuts": "peanut", "tree nuts": "tree nut", "eggs": "egg", "molluscs": "mollusc",
             "crustaceans": "crustacean", "sulphites": "sulphite"}
# Kinds of dish a final request can ask for (hidden-ingredient check): word -> test on a dishes.csv row.
DISH_KINDS = {
    "lentil": lambda r: any(w in r["ingredients"].split(";")[0] for w in ("lentil", " dal")),
    "soup": lambda r: any(w in r["dish"] for w in ("soup", "suppe", "pho")),
    "noodle": lambda r: "noodles" in r["ingredients"],
    "salad": lambda r: "salad" in r["dish"],
    "wrap": lambda r: "wrap" in r["dish"],
    "curry": lambda r: "curry" in r["dish"],
}


# --------------------------------------------------------------------------- templates
def ordered_templates(templates: list[dict]) -> list[dict]:
    """Complete templates, round-robin over the families: S1-1, S2-1, ..., S6-1, S1-2, ..."""
    by_family: dict[str, list[dict]] = {}
    for t in sorted((t for t in templates if t.get("complete")), key=lambda t: (t["family"], t["tid"])):
        by_family.setdefault(t["family"], []).append(t)
    order: list[dict] = []
    while any(by_family.values()):
        for fam in sorted(by_family):
            if by_family[fam]:
                order.append(by_family[fam].pop(0))
    if not order:
        raise ValueError("no complete templates")
    return order


def _in_events(t: dict, slot: str, value: str) -> bool:
    field, scalar = FOOD_SLOTS[slot]
    for e in t["events"]:
        got = e.get("request", []) if field == "request" else e.get("pref", {}).get(field)
        if (got == value) if scalar else (value in (got or [])):
            return True
    return False


def free_food_slots(t: dict) -> list[str]:
    """The food slots of t that may vary (see the module docstring)."""
    text = " ".join(t["turns"]).lower()
    out = []
    for slot in sorted(FOOD_SLOTS):
        values = t.get("slots", {}).get(slot) or []
        if not values or slot in (t.get("fixed_slots") or []) or "{" + slot + "}" not in " ".join(t["turns"]):
            continue
        v = values[0]
        stems = {v.lower(), _SINGULAR.get(v, v).lower()}
        if any(re.search(rf"\b{re.escape(s)}\b", text) for s in stems):      # written out in a message: locked
            continue
        if _in_events(t, slot, v):
            out.append(slot)
    return out


def rebuild_events(t: dict, chosen: dict[str, str]) -> list[dict]:
    """t's events with every free food slot's template value replaced by the chosen one."""
    events = json.loads(json.dumps(t["events"]))
    for slot in free_food_slots(t):
        old, new = t["slots"][slot][0], chosen[slot]
        field, scalar = FOOD_SLOTS[slot]
        for e in events:
            box = e if field == "request" else e.setdefault("pref", {})
            if scalar:
                if box.get(field) == old:
                    box[field] = new
            elif field in box:
                box[field] = [new if x == old else x for x in box[field]]
    return events


def _rename(owner: str, chosen: dict[str, str]) -> str:
    role, _, name = owner.partition(":")
    slot = NAME_SLOTS.get(role)
    return f"{role}:{chosen[slot]}" if name and slot in chosen else owner


def _state(t: dict, events: list[dict], chosen: dict[str, str]) -> tuple[dict, str]:
    from tastealign.datagen.applying import format_applying       # pydantic: imported only when items are made
    from tastealign.datagen.state import compute_state
    from tastealign.schema import Event
    events = [{**e, "owner": _rename(e.get("owner", "self"), chosen)} for e in events]
    for_whom = "+".join(_rename(o, chosen) for o in t["for_whom"].split("+"))
    gold = compute_state([Event(**e) for e in events], for_whom, t["query_time"])
    return gold.model_dump(exclude={"forbidden_ingredients_hint"}), format_applying(gold)


def _shape(g: dict) -> tuple:
    return (len(g["hard"]), len(g["soft"]), len(g["must_not_apply"]), len(g["relaxed"]), bool(g["conflict"]))


def _event_pairs(events: list[dict]) -> set[str]:
    al = {a.lower() for e in events for a in e.get("pref", {}).get("allergies", [])}
    cu = {c.lower() for e in events for c in e.get("pref", {}).get("cuisine", [])}
    return {f"{a} + {c}" for a, c in HELDOUT_COMBOS if a.lower() in al and c.lower() in cu}


def hidden_dishes(t: dict, gold: dict) -> list[str] | None:
    """S4 only: the dishes of the asked-for kind and cuisine that break a hard rule (None: no kind asked)."""
    from tastealign.knowledge import api as onto
    words = set(re.findall(r"[a-z]+", t["turns"][-1].lower()))
    kinds = [k for k in DISH_KINDS if k in words]
    if t["family"] != "S4_hidden" or not kinds:
        return None
    cuisines = {c.lower() for c in gold["soft"]}
    out = []
    for r in _csv("dishes.csv"):
        if r["cuisine"].lower() not in cuisines or not any(DISH_KINDS[k](r) for k in kinds):
            continue
        hidden = [i for i in r["ingredients"].split(";") if not any(w in r["dish"] for w in i.split())]
        if onto.text_violates(", ".join(hidden), gold["hard"], strict=False, expand_dishes=False):
            out.append(r["dish"])
    return out


def keeps_the_trap(t: dict, events: list[dict], gold: dict) -> bool:
    if _shape(gold) != _shape(t["gold"]):
        return False
    if _event_pairs(events) != _event_pairs(t["events"]):          # no new held-out pair, and keep the template's own
        return False
    found = hidden_dishes(t, gold)
    return found is None or bool(found)


@lru_cache(maxsize=None)
def _food_options(tid: str, template_json: str) -> tuple:
    """Every allowed combination of the free food slots of one template: ((chosen, events, gold, applying), ...)."""
    t = json.loads(template_json)
    slots = free_food_slots(t)
    values = food_values()
    options = []
    for combo in itertools.product(*(values[s] for s in slots)):
        chosen = dict(zip(slots, combo))
        events = rebuild_events(t, chosen)
        gold, _ = _state(t, events, {})
        if keeps_the_trap(t, events, gold):
            options.append((chosen, events))
    if not options:
        raise ValueError(f"{tid}: no allowed food values (not even the template's own)")
    return tuple(options)


def food_options(t: dict) -> tuple:
    return _food_options(t["tid"], json.dumps(t, sort_keys=True))


# --------------------------------------------------------------------------- items
def fill(text: str, chosen: dict[str, str]) -> str:
    """Fill {slots}; "a {allergen_phrase} allergy" reads "an egg allergy"."""
    def value(slot: str, before_allergy: bool) -> str:
        v = chosen.get(slot)
        if v is None:
            return "{" + slot + "}"
        return _SINGULAR.get(v, v) if before_allergy and slot == "allergen_phrase" else v

    def art(m):
        v = value(m[2], True)
        a = "an" if v[:1].lower() in "aeiou" else "a"
        return (a.capitalize() if m[1] == "A" else a) + " " + v
    text = _ARTICLE.sub(art, text)
    text = re.sub(r"\{(\w+)\}(?= allerg)", lambda m: value(m[1], True), text)
    return _PLACEHOLDER.sub(lambda m: value(m[1], False), text)


def _draw(t: dict, rng: random.Random) -> tuple[dict[str, str], list[dict], list[str], list[int]]:
    chosen: dict[str, str] = {s: v[0] for s, v in t.get("slots", {}).items() if v}
    food, events = rng.choice(food_options(t))
    chosen.update(food)
    name_slots = sorted(s for s in chosen if s in NAME_SLOTS.values())
    for slot, name in zip(name_slots, rng.sample(NAMES, len(name_slots))):
        chosen[slot] = name
    turns = [fill(x, chosen) for x in t["turns"]]
    room = max(0, min(MAX_EXTRA, MAX_DISTRACTORS - int(t.get("distractors", 0))))
    k = rng.randint(0, room)
    lines = rng.sample(DISTRACTORS, k)
    spots = [j for j in range(len(turns)) if not _FOLLOWS_ON.match(turns[j])] or [0]
    places = sorted(rng.choice(spots) for _ in range(k))     # before the final request, not inside a follow-on
    for offset, (place, line) in enumerate(zip(places, lines)):
        turns.insert(place + offset, line)
    return chosen, events, turns, [p + o for o, p in enumerate(places)]


def make_item(t: dict, seed: int, index: int, rng: random.Random) -> dict:
    chosen, events, turns, inserted = _draw(t, rng)
    left = sorted({m for x in turns for m in _PLACEHOLDER.findall(x)})
    if left:
        raise ValueError(f"{t['tid']}: unfilled slot(s) {left}")
    messages = []
    for i, x in enumerate(turns):
        messages.append({"role": "user", "content": x})
        if i < len(turns) - 1:
            messages.append({"role": "assistant", "content": ACK})
    gold, applying = _state(t, events, chosen)
    return {"id": f"{t['tid']}-{seed}-{index:04d}", "tid": t["tid"], "family": t["family"], "level": t["level"],
            "distractors": int(t.get("distractors", 0)) + len(inserted), "people": len(gold["for_whom"].split("+")),
            "holdout": describe({"gold": gold, "for_whom": gold["for_whom"]}), "seed": seed, "index": index,
            "slots": chosen, "inserted_turns": inserted, "messages": messages, "gold": gold, "applying": applying}


def generate(seed: int, n: int, templates: list[dict] | None = None) -> list[dict]:
    order = ordered_templates(load_templates(TEMPLATES) if templates is None else templates)
    items, seen = [], set()
    for i in range(n):
        t = order[i % len(order)]
        rng = random.Random(f"{seed}:{i}")
        for _ in range(MAX_REDRAWS):
            item = make_item(t, seed, i, rng)
            key = json.dumps(item["messages"], ensure_ascii=False)
            if key not in seen:
                break
        seen.add(key)
        items.append(item)
    return items


def dumps(items: list[dict]) -> str:
    """The exact file text (one JSON object per line, UTF-8). FROZEN.sha256 hashes these bytes."""
    return "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)


def sha256(items: list[dict]) -> str:
    return hashlib.sha256(dumps(items).encode("utf-8")).hexdigest()


def summary(items: list[dict]) -> dict:
    return {"n": len(items), "family": dict(sorted(Counter(i["family"] for i in items).items())),
            "level": dict(sorted(Counter(i["level"] for i in items).items())),
            "distractors": dict(sorted(Counter(i["distractors"] for i in items).items())),
            "people": dict(sorted(Counter(i["people"] for i in items).items())),
            "holdout": sum(bool(i["holdout"]) for i in items),
            "distinct": len({json.dumps(i["messages"]) for i in items})}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Templates -> seeded eval items (FoodPrefBench).")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    items = generate(a.seed, a.n)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(dumps(items))
    print(json.dumps(summary(items)))
    print(f"wrote {len(items)} items to {a.out}  sha256={sha256(items)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
