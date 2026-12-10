"""Substitutions and ingredient lists in parentheses (normalize.parse_mentions), used by api, check_hard and validators.chosen.

Diet rules are checked with strict=False here ("vegetable broth" is only an unsure vegan item); allergies with strict=True.
"""
import pytest

from tastealign.knowledge import api as onto
from tastealign.knowledge.normalize import parse_mentions
from tastealign.validators.hard import check_hard, unknowns, violations


@pytest.mark.parametrize("text", [
    "chicken broth (substituted with vegetable broth)",
    "chicken broth (substituted with vegetable broth), rice",
    "chicken broth, substituted with vegetable broth",
    "vegetable broth instead of chicken broth",
    "vegetable broth (in place of chicken broth)",
    "swap chicken broth for vegetable broth",
    "chicken stock (replaced by vegetable stock)",
])
def test_only_the_replacement_counts(text):
    assert onto.text_violates(text, ["vegan"], strict=False) == []


@pytest.mark.parametrize("text,hard,expected", [
    ("chicken broth", ["vegan"], ["vegan"]),
    ("chicken broth (substituted with vegetable broth), chicken breast", ["vegan"], ["vegan"]),   # a real chicken item is still caught
    ("butter (substituted with peanut butter)", ["no peanuts"], ["no peanuts"]),                   # the REPLACEMENT is the problem
    ("butter, substituted with peanut butter", ["no peanuts"], ["no peanuts"]),
    ("peanut oil (replaced by olive oil)", ["no peanuts"], []),
    ("milk (substituted with oat milk)", ["no milk"], []),
    ("oat milk (instead of milk)", ["no milk"], []),
])
def test_substitution_safety(text, hard, expected):
    assert onto.text_violates(text, hard, strict=False) == expected


@pytest.mark.parametrize("text,hard", [
    ("spice mix (cumin, sesame)", ["no sesame"]),
    ("salad (peanuts)", ["no peanuts"]),
    ("sauce (contains peanuts)", ["no peanuts"]),
    ("dressing (with sesame)", ["no sesame"]),
    ("stir-fry (chicken)", ["vegan"]),
    ("curry (with fish sauce)", ["vegan"]),
    ("sauce (peanut butter and soy)", ["no peanuts"]),
])
def test_ingredients_listed_in_parentheses_count(text, hard):
    assert onto.text_violates(text, hard, strict=False) == hard


@pytest.mark.parametrize("text,hard", [
    ("olive oil (for frying)", ["no olives"]),
    ("rice (optional)", ["vegan"]),
    ("onion (chopped)", ["no raw onion"]),
    ("rice flour (about 200 g)", ["no gluten"]),       # was "flour": plain flour is now wheat flour
    ("soy sauce (gluten-free)", ["no gluten"]),
    ("Mujaddara with salad (no tahini)", ["no sesame"]),
])
def test_notes_in_parentheses_are_still_ignored(text, hard):
    assert onto.text_violates(text, hard, strict=False) == []


def test_notes_do_not_become_unknown_ingredients():
    r = check_hard(["rice (optional)", "salt (to taste)", "tomato (chopped)", "pasta (about 200 g)", "olive oil (for frying)"], ["vegan"])
    assert unknowns(r) == [] and violations(r) == []


def test_check_hard_sees_the_listed_ingredient():
    r = violations(check_hard(["spice mix (cumin, sesame)"], ["no sesame"]))
    assert r and r[0]["constraint"] == "no sesame"


def test_parse_mentions_splits_the_list_and_keeps_the_notes_out():
    ms = parse_mentions("spice mix (cumin, sesame), rice (optional), butter (substituted with peanut butter)")
    assert [m.text for m in ms] == ["spice mix", "cumin", "sesame", "rice", "peanut butter"]


@pytest.mark.parametrize("text,expected", [
    ("substitute tofu for chicken", []),                              # "substitute B for A" means use B
    ("substituting tofu for the chicken", []),
    ("substitute chicken with tofu", []),
    ("swap chicken for tofu", []),
    ("substitute tofu for chicken, chicken breast", ["vegan"]),
])
def test_substitute_b_for_a_means_use_b(text, expected):
    assert onto.text_violates(text, ["vegan"], strict=False) == expected
