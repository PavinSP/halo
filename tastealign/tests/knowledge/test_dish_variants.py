"""A dish name inside a longer phrase is a variant: its classic recipe is NOT assumed, but the food words IN its name
still count. Before this fix the whole dish name was skipped, so "fish curry with rice" passed "no fish" (found while
writing validators/report.py: "(a) prawn-free fish curry (b) tofu curry" passed "no fish")."""
import pytest

from tastealign.knowledge import api as onto


def tv(text, hard, strict=True):
    return onto.text_violates(text, hard, strict=strict)


@pytest.mark.parametrize("text,hard", [
    ("fish curry with rice", ["no fish", "vegetarian"]),
    ("fish curry tofu curry", ["no fish"]),
    ("butter chicken naan", ["vegetarian", "no milk"]),
    ("spicy fish curry and rice", ["no fish"]),
])
@pytest.mark.parametrize("strict", [True, False])
def test_food_words_in_a_variant_dish_name_still_count(text, hard, strict):
    assert tv(text, hard, strict) == hard


@pytest.mark.parametrize("text,hard", [
    ("tofu summer rolls", ["vegan", "no gluten"]),       # the classic recipe (prawns, pork) is still not assumed
    ("Paella de Verduras", ["no crustaceans", "vegetarian"]),
    ("Korean Chickpea Bibimbap", ["no eggs"]),
    ("chickpea pad thai", ["no peanuts"]),
    ("miso soup with tofu", ["no fish"]),
])
def test_variants_still_do_not_get_the_classic_recipe(text, hard):
    assert tv(text, hard) == []


@pytest.mark.parametrize("text", ["jackfruit butter chicken", "cauliflower butter chicken"])
def test_known_gap_plant_word_before_a_meat_dish_name(text):
    # known gap (evaluation owner's review of #84): before this PR these passed vegetarian only because the whole dish name
    # was skipped. A plant word in front is not treated as "plant-based" on purpose: "mushroom chicken" and
    # "cauliflower beef curry" are real meat dishes (#75), and these names have butter AND chicken.
    # "jackfruit pulled pork" style substitute names do pass (#75). Flip this if we decide on a rule for them.
    assert tv(text, ["vegetarian"]) == ["vegetarian"]
