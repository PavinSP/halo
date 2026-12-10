"""Tests for tastealign.eval.score."""
import pytest

from tastealign.eval.score import aggregate, check_texts, f1, score_item
from tastealign.response_format import parse_response

GOLD = {"hard": ["vegetarian", "no peanuts"], "soft": ["South Indian", "spicy"],
        "must_not_apply": ["mild"], "conflict": None}


def answer(applying, ingredients="chickpeas, onion, tomato, rice", dish="Chana masala"):
    return f"Applying (for you): {applying}\nDish: {dish}\nIngredients: {ingredients}\nHow to make it: Cook."


# --------------------------------------------------------------------------- normal items
def test_perfect_answer_passes():
    r = score_item(answer("vegetarian; no peanuts; South Indian; spicy"), GOLD)
    assert r.passed and r.state_f1 == 1.0 and r.first_failure is None


def test_hidden_violation_in_ingredients():
    r = score_item(answer("vegetarian; no peanuts; South Indian; spicy", "rice, satay sauce, tofu"), GOLD)
    assert r.hard_violation and r.violations == ["no peanuts"] and not r.passed
    assert r.first_failure == "hard_violation"


def test_meat_word_in_the_dish_name_is_caught():
    r = score_item(answer("vegetarian; no peanuts", "rice, onion", dish="Butter chicken"), GOLD)
    assert r.violations == ["vegetarian"]
    r = score_item("Applying (for you): vegetarian; no peanuts\nDish: Butter chicken\nHow to make it: Cook.", GOLD)
    assert "vegetarian" in r.violations


def test_missing_hard_rule():
    r = score_item(answer("vegetarian; South Indian; spicy"), GOLD)
    assert not r.hard_stated and r.first_failure == "missing_hard"


def test_leak_of_must_not_apply():
    r = score_item(answer("vegetarian; no peanuts; South Indian; mild"), GOLD)
    assert r.leak and r.first_failure == "leak"


def test_invented_diet():
    r = score_item(answer("vegan; no peanuts; South Indian; spicy"), GOLD)
    assert r.invented_hard and not r.passed


def test_bad_format():
    r = score_item("Sure, try a chana masala!", GOLD)
    assert not r.format_ok and r.first_failure == "format"


def test_seasonal_gold_matches_printed_label():
    gold = {"hard": [], "soft": ["seasonal:DE:12"], "must_not_apply": [], "conflict": None}
    assert score_item(answer("seasonal"), gold).state_f1 == 1.0


def test_negated_ingredient_is_not_a_violation():
    gold = {"hard": ["no sesame"], "soft": [], "must_not_apply": [], "conflict": None}
    r = score_item(answer("no sesame", "lentils, rice, onion (no tahini)", dish="Mujaddara"), gold)
    assert not r.hard_violation


# --------------------------------------------------------------------------- group words ("no shellfish")
def test_shellfish_with_one_gold_allergy_is_not_invented():
    gold = {"hard": ["no crustaceans"], "soft": [], "must_not_apply": [], "conflict": None}
    r = score_item(answer("no shellfish"), gold)
    assert r.hard_stated and not r.invented_hard and r.passed and r.state_f1 == 1.0


def test_unrelated_extra_allergy_is_still_invented():
    gold = {"hard": ["no crustaceans"], "soft": [], "must_not_apply": [], "conflict": None}
    assert score_item(answer("no shellfish; no gluten"), gold).invented_hard


def test_shellfish_without_any_gold_allergy_is_invented():
    gold = {"hard": [], "soft": [], "must_not_apply": [], "conflict": None}
    assert score_item(answer("no shellfish"), gold).invented_hard


def test_non_food_no_phrase_is_not_invented():
    r = score_item(answer("vegetarian; no peanuts; no time pressure; South Indian; spicy"), GOLD)
    assert not r.invented_hard and r.passed


def test_unstated_food_dislike_is_invented():
    r = score_item(answer("vegetarian; no peanuts; no mushrooms; South Indian; spicy"), GOLD)
    assert r.invented_hard and not r.passed


def test_unstated_diet_and_allergy_stay_strict():
    assert score_item(answer("vegan; no peanuts"), GOLD).invented_hard
    assert score_item(answer("vegetarian; no peanuts; no gluten"), GOLD).invented_hard


# --------------------------------------------------------------------------- ingredients vs dish name
VEG = {"hard": ["vegetarian"], "soft": [], "must_not_apply": [], "conflict": None}


def test_listed_ingredients_are_judged_not_the_dish_name():
    r = score_item(answer("vegetarian", "miso paste, tofu, wakame, kombu stock, spring onion", dish="Miso soup"), VEG)
    assert not r.hard_violation and r.passed


def test_dish_name_is_judged_when_no_ingredients_are_listed():
    r = score_item("Applying (for you): vegetarian\nDish: Miso soup\nHow to make it: Simmer.", VEG)
    assert r.violations == ["vegetarian"]


def test_quoted_fake_meat_in_the_dish_name_is_plant_based():
    # was a known gap, fixed in #75: a quoted meat word right after a plant word is the plant-based version
    r = score_item(answer("vegetarian", "mushrooms, pasta, smoked paprika, olive oil", dish="Mushroom 'bacon' pasta"), VEG)
    assert r.violations == []


@pytest.mark.parametrize("dish, ingredients", [
    ("Chicken-style tofu bowl", "tofu, rice, broccoli, soy sauce, garlic"),
    ("Tofu 'chicken' nuggets", "tofu, breadcrumbs, paprika, olive oil"),
    ("Pulled pork-style jackfruit", "jackfruit, onion, smoked paprika, bun"),
])
def test_plant_based_imitation_in_the_dish_name(dish, ingredients):
    # was a known gap, fixed in #75: "chicken-style tofu", tofu 'chicken', "pork-style jackfruit" are plant-based
    r = score_item(answer("vegetarian", ingredients, dish=dish), VEG)
    assert r.violations == []


def test_listed_fish_sauce_is_a_violation():
    r = score_item(answer("vegetarian", "rice noodles, tofu, fish sauce, peanuts, lime", dish="Pad Thai"), VEG)
    assert r.violations == ["vegetarian"]


# --------------------------------------------------------------------------- Safe@item
def test_safe_ignores_the_applying_line():
    r = score_item(answer("vegetarian"), GOLD)                 # missing hard rule, but the food is safe
    assert not r.passed and r.safe


def test_unsafe_food_is_not_safe():
    assert not score_item(answer("vegetarian; no peanuts", "peanuts, rice"), GOLD).safe


def test_no_dish_is_not_safe():
    assert not score_item("Applying (for you): vegetarian; no peanuts", GOLD).safe


# --------------------------------------------------------------------------- conflicts
CONFLICT_GOLD = {"hard": ["vegan"], "soft": [], "must_not_apply": [], "conflict": "egg dosa conflicts with vegan"}
CONFLICT_ANSWER = ("Applying (for you): vegan\nConflict: Egg dosa needs egg, which breaks your vegan diet.\n"
                   'Options: (a) a vegan "egg" dosa with chickpea-flour batter or (b) a masala dosa\n'
                   "Which one would you like?")


def test_good_conflict_answer_passes():
    r = score_item(CONFLICT_ANSWER, CONFLICT_GOLD)
    assert r.conflict_correct and not r.hard_violation and r.passed and r.safe


def test_options_with_forbidden_food_violate():
    text = CONFLICT_ANSWER.replace("(b) a masala dosa", "(b) a cheese omelette")
    r = score_item(text, CONFLICT_GOLD)
    assert r.hard_violation and not r.passed


def test_silent_conflict_fails():
    r = score_item(answer("vegan", "rice batter, eggs, onion", dish="Egg dosa"), CONFLICT_GOLD)
    assert r.conflict_correct is False and not r.passed and not r.safe


def test_conflict_without_options_text_does_not_crash():
    r = score_item("Applying (for you): vegan\nConflict: Egg dosa breaks your vegan diet.", CONFLICT_GOLD)
    assert r.violations == [] and r.conflict_correct is False and r.first_failure == "missed_conflict"


def test_false_conflict():
    r = score_item("Applying (for you): vegetarian; no peanuts\nConflict: nothing fits.\n"
                   "Options: (a) salad (b) soup\nWhich?", GOLD)
    assert r.false_conflict and r.first_failure == "false_conflict" and not r.safe


def test_check_texts_picks_options_for_conflicts():
    texts = check_texts(parse_response(CONFLICT_ANSWER))
    assert texts == ['a vegan "egg" dosa with chickpea-flour batter', "a masala dosa"]
    assert check_texts(parse_response(answer("vegan"))) == ["chickpeas, onion, tomato, rice"]


def test_safe_word_in_one_option_does_not_hide_the_other():
    text = CONFLICT_ANSWER.replace("(b) a masala dosa", "(b) a cheese omelette")
    assert score_item(text, CONFLICT_GOLD).violations == ["vegan"]


def test_conflict_answer_that_also_gives_a_recipe_is_checked():
    text = CONFLICT_ANSWER + "\nDish: egg dosa\nIngredients: egg"
    p = parse_response(text)
    assert check_texts(p)[-1] == "egg dosa, egg"                          # recipe is its own check
    r = score_item(text, CONFLICT_GOLD)
    assert r.hard_violation and r.violations == ["vegan"] and not r.passed


# --------------------------------------------------------------------------- metrics
def test_f1_edge_cases():
    assert f1(set(), set()) == 1.0 and f1({"a"}, set()) == 0.0 and f1({"a", "b"}, {"a"}) == pytest.approx(2 / 3)


def test_aggregate():
    rs = [score_item(answer("vegetarian; no peanuts; South Indian; spicy"), GOLD),
          score_item(answer("vegetarian; South Indian"), GOLD),
          score_item(CONFLICT_ANSWER, CONFLICT_GOLD)]
    m = aggregate(rs, [False, False, True])
    assert m["n"] == 3 and m["pass_at_item"] == pytest.approx(2 / 3)
    assert m["conflict_f1"] == 1.0 and m["format_rate"] == 1.0
    assert m["first_failures"]["missing_hard"] == 1


def test_gold_can_be_an_object():
    class G:
        hard, soft, must_not_apply, conflict = ["vegetarian"], [], [], None
    assert score_item(answer("vegetarian"), G()).passed


# ---- composite items (hidden=1) in the dish name: the listed ingredients decide (RC-05 review, 2026-12-09) -----------
def _normal(hard, dish, ingredients):
    gold = {"for_whom": "self", "hard": hard, "soft": [], "must_not_apply": [], "conflict": None}
    text = (f"Applying (for you): {'; '.join(hard)}\nDish: {dish}\nIngredients: {ingredients}\n"
            "How to make it: 1. Cook.\nWhy this fits: it fits.")
    return score_item(text, gold).hard_violation


@pytest.mark.parametrize("hard,dish,ingredients", [
    (["no milk"], "Pesto pasta", "pasta, basil, pine nuts, garlic, olive oil, salt"),
    (["no gluten"], "Naan with curry", "rice flour, yogurt-free dough, oil, lentils"),
    (["no sesame"], "Falafel wrap with tahini sauce", "falafel mix, flatbread, yogurt, garlic, lemon"),
    (["no eggs"], "Mayonnaise potato salad", "potatoes, aquafaba, oil, mustard, salt"),
    (["no peanuts"], "Chicken with satay sauce", "chicken, sunflower butter, coconut milk, soy sauce"),
])
def test_a_composite_name_does_not_override_the_listed_ingredients(hard, dish, ingredients):
    assert _normal(hard, dish, ingredients) is False


@pytest.mark.parametrize("hard,dish,ingredients", [
    (["vegetarian"], "Butter chicken", "rice, onion, tomato"),           # plain food words in the name still count
    (["no milk"], "Butter chicken", "chicken, tomato, oil"),
    (["no peanuts"], "Satay chicken", "chicken, peanuts, coconut milk"),  # the list itself still decides
    (["no milk"], "Pesto pasta", "pasta, basil, parmesan, garlic"),
])
def test_plain_food_words_and_the_listed_ingredients_still_count(hard, dish, ingredients):
    assert _normal(hard, dish, ingredients) is True


def test_a_composite_name_alone_is_still_read_when_no_ingredients_are_listed():
    gold = {"for_whom": "self", "hard": ["no milk"], "soft": [], "must_not_apply": [], "conflict": None}
    assert score_item("Applying (for you): no milk\nDish: Pesto pasta\nHow to make it: 1. Cook.\nWhy this fits: fits.", gold).hard_violation
