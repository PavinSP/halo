"""Tests for ingredient-mention normalisation (tastealign/knowledge/normalize.py)."""
import pytest

from tastealign.knowledge.normalize import candidates, normalize, split_ingredients, strip_quantity


@pytest.mark.parametrize("raw,expected", [
    ("2 tbsp toasted sesame oil", "sesame oil"),                  # plan example
    ("2 tbsp toasted sesame oil (optional)", "sesame oil"),
    ("1 x 400 g can of chickpeas, drained", "chickpeas"),
    ("3 cloves garlic, minced", "garlic"),
    ("½ cup Greek-style yoghurt, chilled", "greek-style yoghurt"),
    ("1/2 tsp turmeric", "turmeric"),
    ("200g paneer", "paneer"),
    ("Salt to taste", "salt"),
    ("a pinch of asafoetida", "asafoetida"),
    ("2 EL Erdnussbutter", "erdnussbutter"),                      # German units
    ("coriander for garnish", "coriander"),
    ("  Finely   chopped  ONION ", "onion"),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_meaningful_words_are_kept():
    # "fresh", "dried" and "whole" change what an ingredient is, so they stay
    assert strip_quantity("250 g fresh pasta") == "fresh pasta"
    assert normalize("dried apricots") == "dried apricots"


def test_spice_named_like_a_unit_survives():
    assert normalize("cloves") == "cloves"                        # the spice, not a unit


def test_candidates_include_singular():
    assert "chickpea" in candidates("chickpeas")
    assert "peanuts" in candidates("peanut")


def test_split_ingredients_respects_parentheses():
    assert split_ingredients("rice, dal (toor, moong), ghee; salt") == ["rice", "dal (toor, moong)", "ghee", "salt"]
    assert split_ingredients("") == []
