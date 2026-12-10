"""Held-out combinations: scenarios the TRAINING and VALIDATION data must never contain, because the evaluation uses them
(evaluation owner, 2026-12-08: sesame+Ethiopian, lupin+German, molluscs+Korean, celery+Mexican, mustard+Thai, and a meal for 3 people).

A scenario touches a combination when ANY person in it (events, persona) has the allergy AND the cuisine appears anywhere in it
(any person's cuisine preference, or the persona's origin cuisine). This is deliberately wider than the final gold state:
the conversation text may mention either side, and the eval must not have seen the pair.
"""
from __future__ import annotations

from typing import Callable, Iterable

from tastealign.datagen.events import Scenario, build

MAX_TRIES = 200


def _allergies(sc: Scenario) -> set[str]:
    found = set(sc.persona.get("self_pref", {}).get("allergies", []))
    for e in sc.events:
        found |= set(e.pref.allergies)
    return {a.lower() for a in found}


def _cuisines(sc: Scenario) -> set[str]:
    found = set(sc.persona.get("self_pref", {}).get("cuisine", []))
    if sc.persona.get("origin_cuisine"):
        found.add(sc.persona["origin_cuisine"])
    for e in sc.events:
        found |= set(e.pref.cuisine)
    return {c.lower() for c in found}


def n_people(sc: Scenario) -> int:
    return len(sc.for_whom.split("+"))


def touches(sc: Scenario, combos: Iterable[Iterable[str]], max_people: int | None = None) -> bool:
    """True if `sc` contains a held-out (allergy, cuisine) pair or a meal for more than `max_people` people."""
    if max_people is not None and n_people(sc) > max_people:
        return True
    al, cu = _allergies(sc), _cuisines(sc)
    return any(a.lower() in al and c.lower() in cu for a, c in combos)


def build_clear(family: str, seed: int, idx: int, combos: Iterable[Iterable[str]] = (), max_people: int | None = None,
                builder: Callable[[str, int, int], Scenario] = build) -> Scenario:
    """Like events.build, but if the scenario touches a held-out combination, deterministically draw the next one
    (idx + k * 1_000_003). The record id and the family counts stay the same."""
    combos = [tuple(c) for c in combos]
    for k in range(MAX_TRIES):
        sc = builder(family, seed, idx + k * 1_000_003)
        if not touches(sc, combos, max_people):
            return sc
    raise RuntimeError(f"no scenario outside the held-out set after {MAX_TRIES} draws for {family} #{idx}")
