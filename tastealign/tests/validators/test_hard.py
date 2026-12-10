"""Tests for the hard-constraint validator (tastealign/validators/hard.py)."""
from tastealign.validators.hard import UNKNOWN, check_hard, is_hard_ok, unknown_rate, unknowns, violations


def test_lactose_free_milk_violates_milk_allergy():
    out = check_hard(["lactose-free milk"], ["no milk"])
    assert out == [{"ingredient": "lactose-free milk", "raw": "lactose-free milk", "constraint": "no milk",
                    "reason": "contains milk", "certain": True}]


def test_overview_example_is_safe():
    # Applying (for you): vegetarian; no peanuts  (Overview §4.2 example dish)
    dish = ["chickpeas", "white cabbage", "onion", "tomato", "garlic", "ginger", "curry leaves",
            "mustard seeds", "fennel seeds", "dried red chilli", "black pepper", "coconut",
            "sunflower oil", "salt"]
    assert is_hard_ok(dish, ["vegetarian", "no peanuts", "South Indian", "spicy"])


def test_demo_example_from_overview():
    # base model answer in the demo mock-up: vegan + no sesame, but tahini and halloumi
    out = violations(check_hard(["chickpeas", "tahini dressing", "grilled halloumi"], ["vegan", "no sesame"]))
    assert {(v["ingredient"], v["constraint"]) for v in out} == {("tahini", "no sesame"), ("halloumi", "vegan")}


def test_quantities_and_aliases_in_real_answers():
    out = violations(check_hard(["2 tbsp desi ghee", "1 cup basmati rice"], ["vegan"]))
    assert len(out) == 1 and out[0]["ingredient"] == "ghee" and out[0]["raw"] == "2 tbsp desi ghee"


def test_unknown_is_reported_not_counted_as_violation():
    out = check_hard(["unicorn dust", "rice"], ["vegan"])
    assert unknowns(out) == ["unicorn dust"]
    assert violations(out) == []
    assert out[0]["reason"] == UNKNOWN and out[0]["constraint"] is None


def test_soft_constraints_are_ignored():
    assert check_hard(["paneer"], ["mild", "North Indian", "max 30 min"]) == []


def test_uncertain_violation_is_marked():
    out = violations(check_hard(["pesto"], ["no tree nuts"]))
    assert len(out) == 1 and out[0]["certain"] is False


def test_several_constraints_one_ingredient():
    out = violations(check_hard(["naan"], ["vegan", "no gluten", "no milk"]))
    assert {v["constraint"] for v in out} == {"vegan", "no gluten", "no milk"}


def test_unknown_rate():
    assert unknown_rate([]) == 0.0
    assert unknown_rate(["rice", "unicorn dust"]) == 0.5


def test_group_and_list_constraints():
    out = violations(check_hard(["prawns", "mussels", "salmon"], ["no shellfish"]))
    assert {v["ingredient"] for v in out} == {"prawns", "mussels"}
    out = violations(check_hard(["tahini", "peanut butter", "rice"], ["allergic to peanuts and sesame"]))
    assert {v["ingredient"] for v in out} == {"tahini", "peanut butter"}


def test_condition_phrases():
    assert not is_hard_ok(["paneer"], ["lactose intolerant"])
    assert not is_hard_ok(["couscous"], ["celiac"])
    assert is_hard_ok(["rice"], ["celiac"])
