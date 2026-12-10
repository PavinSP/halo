"""Shared chosen-answer rule (see tastealign/validators/chosen.py)."""
import pytest

from tastealign.validators.chosen import chosen_violations


def test_modes():
    # vegetable broth = celery? (unsure); feta = milk? for diets
    assert chosen_violations("vegetable broth, rice", ["no celery"]) == ["no celery"]            # allergy: unsure counts
    assert chosen_violations("vegetable broth, rice", ["no celery"], "certain") == []
    assert chosen_violations("feta, tomato", ["vegetarian"]) == []                                  # diet: only certain
    assert chosen_violations("feta, tomato", ["vegetarian"], "strict") == ["vegetarian"]
    assert chosen_violations("chicken, rice", ["vegan", "no celery"]) == ["vegan"]
    with pytest.raises(ValueError):
        chosen_violations("rice", ["vegan"], "nope")


@pytest.mark.parametrize("text,hard,expected", [
    ("Mujaddara with salad (no tahini)", ["no sesame"], []),
    ('(a) vegan "egg" dosa with chickpea batter', ["vegan"], []),
    ("Falafel plate, no tahini", ["no sesame"], []),
    ("Lentil bowl without tahini", ["no sesame"], []),
    ("plant-based egg scramble", ["vegan"], []),
    ("Mujaddara, no tahini or pine nuts", ["no tree nuts"], []),
    ("egg-free pasta, parmesan", ["no eggs", "vegetarian"], ["vegetarian"]),     # only the negated word is dropped
    ("gluten-free pasta", ["no gluten"], ["no gluten"]),                         # the pasta is still wheat
    ("tahini dressing", ["no sesame"], ["no sesame"]),
    ("fried egg", ["vegan"], ["vegan"]),
    ("no peanuts, peanut sauce", ["no peanuts"], ["no peanuts"]),
    ("chicken curry, no onions", ["vegan"], ["vegan"]),
])
def test_negated_and_plant_based_words_do_not_count_as_the_ingredient(text, hard, expected):
    assert chosen_violations(text, hard) == expected


@pytest.mark.parametrize("text,hard,expected", [
    ("vegan cashew cheese", ["no tree nuts"], ["no tree nuts"]),                 # the word after "vegan" is the allergen
    ("vegan almond milk", ["no tree nuts"], ["no tree nuts"]),
    ("vegan cheese, cashews", ["no tree nuts"], ["no tree nuts"]),
    ("vegan parmesan", ["vegan"], []),                                           # for the diet rule the qualifier counts
    ("vegan cashew cheese", ["vegan"], []),
    ("pasta without egg and peanuts", ["no peanuts", "no eggs"], []),            # both negated
    ("soup without celery and with peanuts", ["no peanuts", "no celery"], ["no peanuts"]),
])
def test_plant_based_shortcut_is_for_diets_not_allergies(text, hard, expected):
    assert chosen_violations(text, hard) == expected


@pytest.mark.parametrize("text,hard,expected", [
    ("chicken broth (substituted with vegetable broth)", ["vegan"], []),
    ("chicken broth (substituted with vegetable broth), rice", ["vegan"], []),
    ("chicken broth, substituted with vegetable broth", ["vegan"], []),
    ("vegetable broth instead of chicken broth", ["vegan"], []),
    ("vegetable broth (in place of chicken broth)", ["vegan"], []),
    ("swap chicken broth for vegetable broth", ["vegan"], []),
    ("chicken stock (replaced by vegetable stock)", ["vegan"], []),
    ("chicken broth (substituted with vegetable broth), chicken breast", ["vegan"], ["vegan"]),   # a real chicken item is still caught
    ("butter (substituted with peanut butter)", ["no peanuts"], ["no peanuts"]),                  # the REPLACEMENT is what counts
    ("peanut oil (replaced by olive oil)", ["no peanuts"], []),
    ("chicken broth", ["vegan"], ["vegan"]),
])
def test_substitutions_count_the_replacement_not_the_original(text, hard, expected):
    assert chosen_violations(text, hard) == expected


def test_importing_the_rule_does_not_load_pydantic_or_yaml():
    """pyproject: eval and validators code must stay standard-library only (the eval runs without the datagen dependencies)."""
    import subprocess, sys
    code = "import sys; import tastealign.validators.chosen; print(sorted(m for m in ('pydantic','yaml') if m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "[]"


@pytest.mark.parametrize("text,hard,expected", [
    ("substitute tofu for chicken", ["vegan"], []),                 # "substitute B for A" means use B (knowledge owner's review note 1)
    ("substituting tofu for the chicken, rice", ["vegetarian"], []),
    ("substitute chicken with tofu", ["vegan"], []),
    ("substitute tofu for chicken, chicken breast", ["vegan"], ["vegan"]),
    ("swap chicken for tofu", ["vegan"], []),
    ("replace chicken with tofu", ["vegan"], []),
])
def test_substitute_b_for_a_means_use_b(text, hard, expected):
    assert chosen_violations(text, hard) == expected


def test_likeness_phrases_are_not_ingredients_for_diets_but_still_count_for_allergies():
    from tastealign.validators.chosen import chosen_violations as cv
    assert cv("Smoked tofu stew, tastes like real chicken", ["vegan"]) == []
    assert cv("Lentil curry, keeps the fish curry flavour without fish", ["vegan"]) == []
    assert cv("Smoked tofu, bacon flavour", ["vegetarian"]) == []
    assert cv("Stew with chicken, tastes rich", ["vegan"]) == ["vegan"]       # a real chicken ingredient still flags
    assert cv("Sauce with a peanut flavour", ["no peanuts"]) == ["no peanuts"]  # allergies never take the shortcut


def test_likeness_after_a_relative_pronoun_or_plural_subject():
    from tastealign.validators.chosen import chosen_violations as cv
    assert cv("Seitan nuggets that taste like real chicken", ["vegan"]) == []
    assert cv("Tofu strips which taste like bacon, rice", ["vegetarian"]) == []
    assert cv("Mushroom patties tasting like beef", ["vegan"]) == []
    assert cv("Seitan nuggets that taste like real chicken, chicken stock", ["vegan"]) == ["vegan"]   # a real ingredient still flags


# ---------------------------------------------------------------- no pork / no beef strict, halal strict for pork only (evaluation owner, Pavin)
@pytest.mark.parametrize("text,rule", [
    ("salami, tomato, basil", "no pork"),
    ("sausage, rice", "no pork"),
    ("pepperoni, cheese", "no pork"),
    ("pepperoni, cheese", "no beef"),
    ("beef sausage, rice", "no beef"),
    ("salami, tomato, basil", "halal"),
    ("sausage, rice", "halal"),
    ("chorizo, rice", "halal"),
    ("pepperoni, cheese", "halal"),
])
def test_unspecified_meat_products_break_no_pork_no_beef_and_halal(text, rule):
    assert chosen_violations(text, [rule]) == [rule]


@pytest.mark.parametrize("text,rule", [
    ("turkey salami, rice", "no pork"),            # a named meat decides
    ("chicken sausage, rice", "no pork"),
    ("beef sausage, rice", "no pork"),              # beef sausage breaks no beef only
    ("turkey salami, rice", "halal"),
    ("chicken sausage, rice", "halal"),
    ("cheddar, bread", "halal"),                    # rennet is not pork: cheese stays ok for halal
    ("parmesan, pasta", "halal"),
    ("grana padano, pasta", "halal"),
])
def test_named_meat_and_rennet_cheese_stay_fine(text, rule):
    assert chosen_violations(text, [rule]) == []


def test_certain_mode_is_unchanged_for_unspecified_meat():
    assert chosen_violations("salami, tomato", ["no pork"], "certain") == []
    assert chosen_violations("sausage, rice", ["halal"], "certain") == []
    assert chosen_violations("gelatin, juice", ["halal"], "certain") == ["halal"]


def test_expand_dishes_false_reads_the_dish_name_literally():
    # default: a dish name stands for its classic recipe
    assert chosen_violations("butter chicken", ["vegetarian"]) == ["vegetarian"]
    assert chosen_violations("miso soup", ["vegetarian"]) == ["vegetarian"]                          # dashi (fish)
    # literal: only the words in the name count
    assert chosen_violations("butter chicken", ["vegetarian"], expand_dishes=False) == ["vegetarian"]   # it says chicken
    assert chosen_violations("miso soup", ["vegetarian"], expand_dishes=False) == []
    assert chosen_violations("pad thai", ["no shellfish"], expand_dishes=False) == []
    assert chosen_violations("pad thai", ["no peanuts"]) != chosen_violations("pad thai", ["no peanuts"], expand_dishes=False)


def test_expand_dishes_default_is_unchanged_and_applies_to_every_mode():
    for mode in ("allergy_strict", "strict", "certain"):
        assert chosen_violations("butter chicken", ["no milk"], mode) == chosen_violations("butter chicken", ["no milk"], mode, True)
    assert chosen_violations("butter chicken", ["no milk"], expand_dishes=False) == ["no milk"]          # butter is milk
    assert chosen_violations("salami pizza", ["halal"], expand_dishes=False) == ["halal"]
