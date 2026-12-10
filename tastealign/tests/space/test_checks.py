import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("space_checks", Path(__file__).resolve().parents[2] / "space" / "checks.py")
checks = importlib.util.module_from_spec(spec); spec.loader.exec_module(checks)


def test_system_prompt_is_the_eval_prompt():
    from tastealign.response_format import SYSTEM_FORMAT
    assert checks.SYSTEM_FORMAT == SYSTEM_FORMAT


def test_check_line_marks_broken_and_clean_answers():
    bad = "Applying (for you): vegan; no sesame\nDish: Hummus bowl\nIngredients: chickpeas, tahini, halloumi, olive oil"
    good = "Applying (for you): vegan; no sesame\nDish: Mujaddara\nIngredients: lentils, rice, onion, olive oil, cumin"
    assert checks.check_line(bad, "vegan; no sesame") == "❌ breaks: vegan; no sesame"
    assert checks.check_line(good, "vegan, no sesame").startswith("✅")
    assert checks.check_line(good, "") == ""


def test_a_mentioned_word_is_not_a_violation():
    answer = ("Applying (for Reza and me): vegan; peanut allergy; no chicken\nDish: Bibimbap\n"
              "Ingredients: rice, tofu, carrot, spinach\nWhy this fits: no peanuts and no chicken.")
    assert checks.check_line(answer, "vegan; no peanuts").startswith("✅")


def test_a_recipe_still_fails_on_its_ingredients():
    tahini = "Dish: Wrap\nIngredients: chickpeas, tahini (sesame-free alternative), parsley"
    kimchi = "Dish: Kimchi Bibimbap\nIngredients: rice, tofu, kimchi"
    assert checks.check_line(tahini, "no sesame") == "❌ breaks: no sesame"
    assert checks.check_line(kimchi, "vegan") == "❌ breaks: vegan"


def test_a_food_only_in_the_name_or_steps_gets_a_warning_not_a_tick():
    answer = ("Dish: Lentil Stew with Lemon-Tahini Sauce\nIngredients: lentils, onion, lemon juice, water\n"
              "How to make it:\n1. Simmer.\n2. For the sauce, blend 2 tablespoons of tahini with water.\n"
              "Why this fits: no sesame.")
    out = checks.check_line(answer, "no sesame")
    assert out.startswith("⚠️") and "no sesame" in out and "✅" not in out


def test_an_answer_with_no_recipe_is_not_marked_clean():
    assert "nothing was checked" in checks.check_line("Sure, try some tahini on toast.", "no sesame")


def test_every_example_rule_is_known():
    from tastealign import vocab
    for _, rules in checks.EXAMPLES:
        for r in checks.parse_rules(rules):
            assert vocab.kind(r), r
