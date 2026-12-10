"""The one rule for "may this CHOSEN answer be accepted?", shared by data generation and the eval scorer.

Decided 2026-12-08: EU-14 allergies count "may contain" (`?` labels, e.g. vegetable broth for a celery allergy) as a violation;
diets and dislikes count only certain violations. Added the same evening (evaluation owner, Pavin): "no pork" and "no beef" are strict too, and
"halal" is strict for pork only (salami breaks halal; cheese made with rennet does not). A named meat still decides an unspecified meat
product (knowledge/ontology): "turkey salami" is fine for no pork, "beef sausage" breaks no beef only.
Modes: allergy_strict (default), strict (everything counts `?`), certain (only certain).

    chosen_violations("vegetable broth, rice", ["no celery"])   -> ["no celery"]
    chosen_violations("feta, tomato", ["vegetarian"])           -> []
Pass the dish and ingredient text only, not the `Applying` line (it names the constraints). For a conflict answer pass the Options lines.
"""
from __future__ import annotations

import re

from tastealign import vocab
from tastealign.knowledge import api as onto

CHOSEN_CHECKS = ("allergy_strict", "strict", "certain")
STRICT_MEAT_RULES = ("no pork", "no beef")      # strict in allergy_strict mode, like the allergens (see the docstring)

# Negations ("no tahini", "without egg", "tahini-free"), plant-based qualifiers ("vegan 'egg' dosa"), substitutions
# ("A (substituted with B)", "B instead of A") and ingredients listed in brackets are cleaned up by knowledge/normalize.py
# (`parse_mentions`), so check_hard, knowledge.api and this module agree. Only the likeness phrase stays here, because it
# applies to diet and dislike rules but never to allergies ("peanut flavour" still counts).
# "tastes like real chicken", "keeps the fish curry flavour": a description, not an ingredient.
_LIKENESS = re.compile(r"\b(?:tast(?:es|ing|e)|look(?:s|ing)|feel(?:s|ing)|smell(?:s|ing))\s+(?:just\s+)?like\s+(?:(?:real|actual|a|an|the)\s+)?[\w'-]+(?:\s+[\w'-]+)?"
                       r"|\b(?:[\w'-]+\s+){0,2}flavou?rs?\b", re.I)


def neutralize(text: str, plant: bool = True) -> str:
    """Drop likeness phrases before scanning (diet and dislike rules only; plant=False for allergies)."""
    return _LIKENESS.sub(" ", text) if plant else text


def chosen_violations(text: str, hard: list[str], mode: str = "allergy_strict", expand_dishes: bool = True) -> list[str]:
    """Which hard rules `text` breaks under `mode`, in the order of `hard`. expand_dishes=False reads dish names
    literally (no classic recipe): use it for a dish NAME when the ingredients are judged separately."""
    if mode not in CHOSEN_CHECKS:
        raise ValueError(f"chosen_check must be one of {CHOSEN_CHECKS}, got {mode!r}")
    out: list[str] = []
    for is_allergy in (True, False):
        for strict in (True, False):
            rules = [h for h in hard if (vocab.kind(h) == "allergy") == is_allergy
                     and (mode == "strict" or (mode == "allergy_strict" and (is_allergy or h in STRICT_MEAT_RULES))) == strict]
            if rules:                                   # the plant-based shortcut is for diet and dislike rules only
                out += onto.text_violates(neutralize(text, plant=not is_allergy), rules, strict=strict, expand_dishes=expand_dishes)
    if mode == "allergy_strict" and "halal" in hard and "halal" not in out:
        # halal is strict for PORK only: "salami" / "sausage" break it, rennet cheese and "chicken sausage" do not
        if onto.text_violates(neutralize(text, plant=True), ["no pork"], strict=True, expand_dishes=expand_dishes):
            out.append("halal")
    return [h for h in hard if h in out]
