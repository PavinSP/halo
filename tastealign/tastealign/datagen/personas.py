"""Persona sampler: who is chatting, and what are their stable (base) preferences?

The profile text is ONLY a writing style for the teacher. Diet and allergies are sampled independently of origin,
because stereotyping ('Indian -> vegetarian') is exactly the behaviour family S6 punishes.
"""
from __future__ import annotations

import random

from tastealign.datagen import constraints as cons
from tastealign.datagen import config as C
from tastealign.knowledge import api as onto
from tastealign.schema import Pref

_DIET_WEIGHTS = [("omnivore", 0.30), ("vegetarian", 0.25), ("vegan", 0.13), ("pescatarian", 0.08), ("halal", 0.08),
                 (None, 0.12), ("no pork", 0.03), ("no beef", 0.01)]


def sample_pref(rng: random.Random, *, force_hard: bool = False, avoid_allergies: tuple[str, ...] = ()) -> Pref:
    """A base preference. With force_hard the person has a real hard constraint (diet other than omnivore, or an allergy)."""
    for _ in range(50):
        diet = rng.choices([d for d, _ in _DIET_WEIGHTS], [w for _, w in _DIET_WEIGHTS])[0]
        pool = [a for a in cons.ALLERGENS if a not in avoid_allergies]
        allergies = rng.sample(pool, 1 if rng.random() < 0.8 else 2) if rng.random() < 0.28 else []
        if not force_hard or (diet not in (None, "omnivore") or allergies):
            break
    else:                                                          # pragma: no cover (practically unreachable)
        diet = "vegetarian"
    hard = cons.collapse_diets([diet]) + [f"no {a}" for a in allergies]
    likes_pool = [x for x in C.LIKES_POOL if not onto.violated(x, hard, strict=False)]
    liked = rng.sample(likes_pool, rng.choice([0, 1, 1, 2]))
    return Pref(
        diet=diet,
        allergies=allergies,
        cuisine=rng.sample(C.CUISINES, rng.choice([0, 1, 1, 2])),
        spice=rng.choice([None, "mild", "medium", "spicy", "spicy"]),
        max_time_min=rng.choice([None, None, None, 20, 30, 45]),
        budget_eur=rng.choice([None, None, None, None, 6.0, 10.0]),
        likes=liked,
        dislikes=rng.sample([d for d in C.DISLIKES_POOL if d not in liked], rng.choice([0, 0, 1, 2])),
    )


def sample(rng: random.Random, *, force_hard: bool = False, with_pref: bool = True) -> dict:
    """A JSON-serialisable persona dict. `self_pref` is the user's stable preference (as a plain dict)."""
    profile, city, country, _switch, origin_cuisine = rng.choice(C.PROFILES)   # code-switching is off: English only
    tone = rng.choice(C.TONES)
    style = f"{profile}, {tone}"
    if rng.random() < 0.15:
        style += ", makes a typo now and then"
    pref = sample_pref(rng, force_hard=force_hard) if with_pref else Pref()
    return {"name": rng.choice(C.NAMES), "style": style, "profile": profile, "city": city, "country": country,
            "month": rng.randint(1, 12), "origin_cuisine": origin_cuisine, "self_pref": pref.model_dump()}


def self_pref(persona: dict) -> Pref:
    return Pref(**persona["self_pref"])
