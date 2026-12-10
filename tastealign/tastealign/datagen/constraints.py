"""Glue between the data generator and the frozen vocabulary contract (tastealign/vocab.py, owner: knowledge owner).

vocab.py decides WHAT a constraint string looks like ("vegan", "no peanuts", "no mushrooms", "budget €8", ...).
This module only adds what the generator needs on top: validating a Pref, collapsing a diet chain, and merging
several people into one (hard, soft, relaxed) triple. It never invents a new constraint spelling.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from tastealign import vocab
from tastealign.knowledge import api as onto
from tastealign.schema import Pref

ALLERGENS = list(vocab.EU14)
DIET_CHAIN = ["vegan", "vegetarian", "pescatarian"]          # strictest first: vegan implies vegetarian implies pescatarian
INDEPENDENT_DIETS = ["halal", "no pork", "no beef"]


def validate_pref(p: Pref) -> None:
    """Raise ValueError if a Pref uses a word outside the contract vocabulary."""
    if p.diet is not None and p.diet != "omnivore" and p.diet not in vocab.DIETS:
        raise ValueError(f"unknown diet {p.diet!r}")
    bad = [a for a in p.allergies if a not in vocab.EU14]
    if bad:
        raise ValueError(f"unknown allergens {bad}")
    for s in p.soft:
        if vocab.canonicalize(s) is None or vocab.is_hard(vocab.canonicalize(s)):
            raise ValueError(f"{s!r} is not a soft constraint of the vocabulary")
    for c in p.cuisine:
        if vocab.canonicalize(c) not in vocab.CUISINES:
            raise ValueError(f"unknown cuisine {c!r}")


def to_strings(p: Pref) -> list[str]:
    """All constraint strings (hard first) of one Pref, in the contract's canonical form."""
    return vocab.to_constraint_strings(p.model_dump())


def scalar_string(field: str, value) -> Optional[str]:
    """Constraint string of a single-valued field; None for 'no constraint' (e.g. omnivore)."""
    if value is None or value == "omnivore":
        return None
    return vocab.to_constraint_strings({field: value})[0]


def collapse_diets(diets: Iterable[Optional[str]]) -> list[str]:
    """Strictest of vegan/vegetarian/pescatarian plus every independent diet (halal, no pork, no beef)."""
    ds = {d for d in diets if d and d != "omnivore"}
    out = [next((d for d in DIET_CHAIN if d in ds), None)] + [d for d in INDEPENDENT_DIETS if d in ds]
    return [d for d in out if d]


def merge(prefs: Iterable[Pref], season: Optional[str] = None) -> tuple[list[str], list[str], list[str]]:
    """Merge the (already time-resolved) prefs of everyone the meal is for -> (hard, soft, relaxed).

    Group rules: hard = union (strictest diet, every allergy, every dislike). Soft: cuisines, likes, style words =
    union; spice, time and budget = the most restrictive value (mildest, shortest, cheapest).
    A soft wish that a hard rule forbids (e.g. 'likes chicken' + vegetarian) is returned in `relaxed`, not in soft.
    """
    prefs = list(prefs)
    hard, soft = vocab.split_hard_soft([p.model_dump() for p in prefs])
    diets = collapse_diets(p.diet for p in prefs)
    hard = diets + [c for c in hard if vocab.kind(c) != "diet"]            # one diet of the chain, in contract order
    hard = sorted(set(hard), key=vocab._hard_sort_key)

    def keep_min(kind: str, rank) -> None:
        vals = [c for c in soft if vocab.kind(c) == kind]
        if len(vals) > 1:
            best = min(vals, key=rank)
            soft[:] = [c for c in soft if vocab.kind(c) != kind or c == best]

    keep_min("time", lambda c: int(re.search(r"\d+", c).group()))
    keep_min("budget", lambda c: float(re.search(r"[\d.]+", c).group()))

    relaxed: list[str] = []
    for c in list(soft):
        if vocab.kind(c) == "like" and onto.violated(c[len("likes "):], hard, strict=False):
            soft.remove(c)
            relaxed.append(c)
    if season:
        soft.append(f"seasonal:{season}")
    return hard, soft, relaxed


def label(constraint: str) -> str:
    """How a constraint is printed in the 'Applying:' line (seasonal:DE:12 -> seasonal)."""
    return "seasonal" if constraint.startswith("seasonal:") else constraint
