"""Tests for the ingredient ontology (tastealign/knowledge/ontology.py)."""
import pytest

from tastealign.knowledge.ontology import load_default


@pytest.fixture(scope="module")
def onto():
    return load_default()


def violates(onto, raw, constraint):
    ing = onto.lookup(raw)
    assert ing is not None, f"unknown ingredient: {raw}"
    return onto.violates(ing, constraint)


# ---------------------------------------------------------------- lookup
@pytest.mark.parametrize("raw,name", [
    ("2 tbsp desi ghee", "ghee"),
    ("Erdnussbutter", "peanut butter"),                           # German alias
    ("dahi", "yogurt"), ("besan", "besan"), ("Sahne", "cream"),   # Indian / German aliases
    ("chickpea", "chickpeas"),                                    # singular of a plural name
    ("peanut", "peanuts"),
    ("tahinni", "tahini"),                                        # typo -> fuzzy match
    ("toasted sesame oil", "sesame oil"),
    ("fresh pasta", "egg noodles"),                               # "fresh" is NOT stripped
    ("a handful of fresh coriander", "coriander"),
])
def test_lookup(onto, raw, name):
    assert onto.lookup(raw).name == name


def test_longest_alias_wins(onto):
    # over-blocking pitfall: these contain a shorter allergen word but are different foods
    assert onto.lookup("butter beans").name == "butter beans"
    assert onto.lookup("coconut milk").name == "coconut milk"
    assert onto.lookup("eggplant").name == "eggplant"
    assert onto.lookup("nutmeg").name == "nutmeg"


def test_lookup_all_finds_every_ingredient_in_a_phrase(onto):
    names = [i.name for i in onto.lookup_all("peanut and sesame dressing")]
    assert names == ["peanuts", "sesame seeds"]


def test_unknown_returns_none(onto):
    assert onto.lookup("unicorn dust") is None
    assert onto.lookup_all("") == []


# ---------------------------------------------------------------- hidden violations (plan §1)
def test_plan_examples(onto):
    assert violates(onto, "ghee", "vegan")
    assert violates(onto, "tahini", "no sesame")
    assert violates(onto, "pesto", "no tree nuts")
    assert violates(onto, "worcestershire sauce", "vegetarian")
    assert violates(onto, "lactose-free milk", "no milk")


@pytest.mark.parametrize("raw,constraint", [
    ("soy sauce", "no gluten"), ("hummus", "no sesame"), ("fish sauce", "vegetarian"),
    ("oyster sauce", "no molluscs"), ("shrimp paste", "no crustaceans"), ("satay sauce", "no peanuts"),
    ("marzipan", "no tree nuts"), ("naan", "vegan"), ("honey", "vegan"), ("gelatin", "vegetarian"),
    ("gelatin", "halal"), ("bacon", "no pork"), ("beer", "halal"), ("paneer", "no milk"),
    ("mayonnaise", "no eggs"), ("curry powder", "no mustard"), ("asafoetida", "no gluten"),
    ("parmesan", "vegetarian"), ("chicken stock", "no chicken"),
])
def test_hidden_violations(onto, raw, constraint):
    assert violates(onto, raw, constraint)


@pytest.mark.parametrize("raw,constraint", [
    ("coconut", "no tree nuts"), ("nutmeg", "no tree nuts"), ("butter beans", "no milk"),
    ("coconut milk", "no milk"), ("besan", "no gluten"), ("buckwheat", "no gluten"),
    ("ghee", "vegetarian"), ("salmon", "pescatarian"), ("tofu", "vegan"), ("chicken", "halal"),
    ("rice", "no peanuts"), ("paneer", "spicy"),                  # soft constraints never violate
])
def test_safe_combinations(onto, raw, constraint):
    assert not violates(onto, raw, constraint)


def test_synonyms_in_constraints(onto):
    assert violates(onto, "ghee", "dairy-free")
    assert violates(onto, "peanut butter", "groundnut allergy")
    assert violates(onto, "seitan", "gluten free")


def test_uncertain_label_counts_as_violation(onto):
    # pine nuts are labelled 'tree nuts?': unsure, so treated as unsafe
    reason = onto.violation_reason(onto.lookup("pine nuts"), "no tree nuts")
    assert reason and "uncertain" in reason


def test_dislike(onto):
    assert violates(onto, "mushrooms", "no mushrooms")
    assert violates(onto, "mushrooms", "no mushroom")
    assert not violates(onto, "spinach", "no mushrooms")


def test_expand(onto):
    assert onto.expand(["no sesame"]) == ["hoisin sauce", "hummus", "sesame oil", "sesame seeds", "tahini", "za'atar"]
    vegan_forbidden = onto.expand(["vegan"])
    assert "ghee" in vegan_forbidden and "honey" in vegan_forbidden and "tofu" not in vegan_forbidden
