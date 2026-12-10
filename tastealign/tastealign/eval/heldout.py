"""Held-out combinations that only the evaluation may use (the training and val data must never contain them).

The same list is in the datagen configs (holdout_combos, holdout_max_people); tests/eval/test_generate_items.py
checks that the two stay equal. Standard library only.
"""
from __future__ import annotations

HELDOUT_COMBOS: list[tuple[str, str]] = [         # (allergy, cuisine)
    ("sesame", "Ethiopian"),
    ("lupin", "German"),
    ("molluscs", "Korean"),
    ("celery", "Mexican"),
    ("mustard", "Thai"),
]
HELDOUT_MIN_PEOPLE = 3                             # a meal for 3 or more people is held out too


def describe(t: dict) -> list[str]:
    """The held-out parts a template or item uses, e.g. ["molluscs + Korean", "meal for 3"]."""
    found = []
    hard = {h.lower() for h in t["gold"]["hard"]} | {m.lower() for m in t["gold"]["must_not_apply"]}
    soft = {s.lower() for s in t["gold"]["soft"]}
    for allergy, cuisine in HELDOUT_COMBOS:
        if f"no {allergy}" in hard and cuisine.lower() in soft:
            found.append(f"{allergy} + {cuisine}")
    if len(t["for_whom"].split("+")) >= HELDOUT_MIN_PEOPLE:
        found.append(f"meal for {len(t['for_whom'].split('+'))}")
    return found
