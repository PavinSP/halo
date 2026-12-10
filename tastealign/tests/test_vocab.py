"""Tests for the shared constraint vocabulary (tastealign/vocab.py)."""
import pytest

from tastealign.vocab import (ALLERGY_STR, DIETS, EU14, canonicalize, canonicalize_all, is_hard, join_items,
                              kind, sort_hard, split_hard_soft, split_items, to_constraint_strings)


def test_eu14_has_14_allergens():
    assert len(EU14) == 14 and len(set(EU14)) == 14
    assert ALLERGY_STR["peanuts"] == "no peanuts"


@pytest.mark.parametrize("raw,expected", [
    ("vegan", "vegan"), ("Plant-based", "vegan"), ("veggie", "vegetarian"),
    ("no meat", "vegetarian"), ("pescetarian", "pescatarian"), ("no pork", "no pork"),
    ("no peanuts", "no peanuts"), ("Groundnut-free", "no peanuts"), ("peanut allergy", "no peanuts"),
    ("allergic to sesame", "no sesame"), ("dairy-free", "no milk"), ("lactose free", "no milk"),
    ("no nuts", "no tree nuts"), ("Gluten free", "no gluten"),
    ("no eggs", "no eggs"), ("no egg", "no eggs"),
    ("no mushrooms", "no mushrooms"),                       # a dislike
    ("south indian", "South Indian"), ("Lebanese cuisine", "Lebanese"),
    ("hot", "spicy"), ("not spicy", "mild"), ("Mild", "mild"),
    ("under 30 minutes", "max 30 min"), ("max 45 min", "max 45 min"), ("≤20 mins", "max 20 min"),
    ("€8", "budget €8"), ("budget 7,50 EUR", "budget €7.5"),
    ("seasonal", "seasonal"), ("seasonal:de:12", "seasonal:DE:12"),
    ("likes chicken", "likes chicken"), ("less creamy", "less creamy"),
])
def test_canonicalize(raw, expected):
    assert canonicalize(raw) == expected


@pytest.mark.parametrize("raw", ["", None, "   ", "hello there", "some very long unrelated sentence"])
def test_canonicalize_rejects_non_constraints(raw):
    assert canonicalize(raw) is None


def test_canonicalize_is_idempotent():
    for c in ["vegan", "no peanuts", "no mushrooms", "South Indian", "max 30 min", "budget €8",
              "seasonal:DE:12", "likes chicken", "spicy"]:
        assert canonicalize(canonicalize(c)) == c


def test_kind_and_is_hard():
    assert kind("vegan") == "diet" and is_hard("vegan")
    assert kind("no sesame") == "allergy" and is_hard("no sesame")
    assert kind("no mushrooms") == "dislike" and is_hard("no mushrooms")
    assert kind("no pork") == "diet"
    for soft in ["spicy", "South Indian", "max 30 min", "budget €8", "seasonal", "likes chicken"]:
        assert not is_hard(soft)


def test_to_constraint_strings_overview_example():
    pref = {"diet": "vegetarian", "allergies": ["peanuts"], "cuisine": ["South Indian"],
            "spice": "spicy", "max_time_min": 30}
    assert to_constraint_strings(pref) == ["vegetarian", "no peanuts", "South Indian", "spicy", "max 30 min"]


def test_hard_constraints_in_canonical_order():
    pref = {"allergies": ["sesame", "gluten"], "dislikes": ["okra"], "diet": "vegan"}
    assert to_constraint_strings(pref) == ["vegan", "no gluten", "no sesame", "no okra"]


def test_split_hard_soft_union_keeps_mildest_spice():
    me = {"diet": "vegan", "spice": "spicy", "cuisine": "Thai"}
    friend = {"allergies": ["milk"], "spice": "mild", "likes": ["chicken"]}
    hard, soft = split_hard_soft([me, friend])
    assert hard == ["vegan", "no milk"]
    assert soft == ["Thai", "mild", "likes chicken"]


def test_split_hard_soft_accepts_strings():
    hard, soft = split_hard_soft(["Spicy", "no peanuts", "vegetarian", "nonsense"])
    assert hard == ["vegetarian", "no peanuts"] and soft == ["spicy"]


def test_split_and_join_items_roundtrip():
    line = "vegetarian; no peanuts;  South Indian ;spicy;"
    items = split_items(line)
    assert items == ["vegetarian", "no peanuts", "South Indian", "spicy"]
    assert split_items(join_items(items)) == items


def test_diets_are_known_to_canonicalize():
    for d in DIETS:
        assert canonicalize(d) == d


# ---------------------------------------------------------------- fixes from Pavin's / data owner's note
@pytest.mark.parametrize("raw,expected", [
    ("no shellfish", ["no crustaceans", "no molluscs"]),          # shellfish = both groups (safer)
    ("shellfish allergy", ["no crustaceans", "no molluscs"]),
    ("allergic to peanuts and sesame", ["no peanuts", "no sesame"]),
    ("no peanuts and sesame", ["no peanuts", "no sesame"]),
    ("no nuts or dairy", ["no tree nuts", "no milk"]),
    ("severe peanut allergy", ["no peanuts"]),                    # intensifier is not part of the rule
    ("a severe sesame allergy", ["no sesame"]),
    ("lactose intolerant", ["no milk"]), ("lactose intolerance", ["no milk"]),
    ("celiac", ["no gluten"]), ("coeliac disease", ["no gluten"]), ("gluten intolerant", ["no gluten"]),
    ("eggless", ["no eggs"]), ("meatless", ["vegetarian"]),
    ("mild", ["mild"]),                                           # spice word stays spice
    ("hello there", []),
])
def test_canonicalize_all(raw, expected):
    assert canonicalize_all(raw) == expected


def test_canonicalize_is_none_when_several_rules():
    assert canonicalize("no shellfish") is None
    assert canonicalize("severe peanut allergy") == "no peanuts"


def test_no_fake_dislikes_from_lists_or_intensifiers():
    for raw in ["allergic to peanuts and sesame", "severe peanut allergy", "no nuts or dairy"]:
        assert all(kind(c) == "allergy" for c in canonicalize_all(raw)), raw


def test_to_constraint_strings_expands_groups():
    assert to_constraint_strings({"allergies": ["shellfish", "peanuts"]}) == \
        ["no crustaceans", "no peanuts", "no molluscs"]


def test_sort_hard():
    assert sort_hard(["no okra", "no sesame", "halal", "vegan", "no sesame"]) == ["vegan", "halal", "no sesame", "no okra"]


# ---------------------------------------------------------------- evaluation owner's notes (2026-12-08)
@pytest.mark.parametrize("raw,expected", [
    ("no spicy food", ["mild"]), ("nothing spicy", ["mild"]), ("not too spicy", ["mild"]),
    ("no rush", []), ("no idea", []), ("no worries", []), ("no restrictions", []), ("no allergies", []),
    ("no mac and cheese", ["no mac and cheese"]),          # a dish name is not split
    ("no peanuts and mushrooms", ["no peanuts", "no mushrooms"]),   # known foods are
    ("no mild cheese", ["no mild cheese"]),                # "mild" only dropped in allergy phrasings
    ("a severe sesame allergy", ["no sesame"]),
    ("Vegan diet", ["vegan"]), ("vegetarian diet", ["vegetarian"]),
    ("now vegetarian", ["vegetarian"]), ("I'm vegan now", ["vegan"]), ("strictly halal", ["halal"]),
    ("no dietary restrictions", []), ("no dietary restriction", []), ("no special requirements", []),
    ("no food allergies", []), ("no strong preferences", []),
])
def test_evaluation_fixes(raw, expected):
    assert canonicalize_all(raw) == expected
