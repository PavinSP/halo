"""Meat-substitute dish names are plant-based versions (diet flags only, allergens stay).

Found reviewing #70: with the dish name checked literally, "Jackfruit pulled pork" (jackfruit listed) failed
vegan, and evaluation owner's known gap "Mushroom 'bacon' pasta" failed vegetarian.
"""
import pytest

from tastealign.knowledge import api as onto


def tv(text, hard, strict=True):
    return onto.text_violates(text, hard, strict=strict)


@pytest.mark.parametrize("text,rule", [
    ("jackfruit pulled pork", "vegan"), ("Jackfruit Pulled Pork Tacos", "vegan"), ("tofu chicken nuggets", "vegetarian"),
    ("seitan steak", "vegan"), ("tempeh bacon", "no pork"), ("tempeh bacon", "halal"), ("smoked tofu ham", "no pork"),
    ("mushroom 'bacon' pasta", "vegetarian"), ("Mushroom “bacon” pasta", "vegetarian"), ('cashew "cheese"', "vegan"),
    ("carrot 'lox' bagel", "pescatarian"), ('jackfruit "pulled pork" sandwich', "vegan"),
    ("chicken-style tofu bowl", "vegetarian"), ("pulled pork-style jackfruit", "no pork"), ("tofu 'chicken' nuggets", "vegetarian"),
])
@pytest.mark.parametrize("strict", [True, False])
def test_substitute_names_pass_the_diet(text, rule, strict):
    assert tv(text, [rule], strict) == []


@pytest.mark.parametrize("text,rule", [
    ("seitan steak", "no gluten"),            # the plant word itself still counts
    ("tofu chicken nuggets", "no soy"),
    ('cashew "cheese"', "no tree nuts"),
])
def test_substitute_names_keep_their_own_allergens(text, rule):
    assert tv(text, [rule]) == [rule]


@pytest.mark.parametrize("text,rule", [
    ("mushroom chicken", "vegetarian"),       # a real chicken dish with mushrooms
    ("cauliflower beef curry", "no beef"),
    ("chicken 'nuggets'", "vegetarian"),      # quotes on a non-meat word: still chicken
    ("grandma's 'famous' chicken", "vegetarian"),
    ("tofu with chicken", "vegetarian"),      # two items
    ("tofu and chicken stir fry", "vegetarian"),
    ("'bacon' and eggs", "vegan"),            # the eggs are real
    ("tofu chicken nuggets with parmesan", "vegetarian"),
    ("butter chicken", "vegetarian"),
    # data owner's review of #75: the rule ends at the meat word, and quotes need a plant word right before them
    ('Texas "pulled pork" sandwich', "vegetarian"),
    ("Smoky 'pulled pork' tacos", "vegan"),
    ("tofu fish sauce noodles", "vegetarian"),
    ("Tofu bacon-wrapped chicken", "vegetarian"),
    ("tofu pork belly", "no pork"),
    ("'Cheese' pizza", "vegan"),
    ("southern-style chicken", "vegetarian"),  # "-style" only counts with an animal word before it and a substitute named
    ("korean-style beef bowl", "no beef"),
    ("chicken-style rice", "vegetarian"),     # no substitute protein: could be real chicken
    ("chicken-style tofu with bacon", "no pork"),
])
def test_real_meat_and_dairy_are_still_caught(text, rule):
    assert tv(text, [rule]) == [rule]
