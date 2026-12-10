"""Fixes from Pavin's RC-02 pilot review and data owner's/evaluation owner's notes (2026-12-08).

Covers the shared qualifier rules in knowledge/normalize.parse_mentions + Ontology.resolve:
negations, "X-free", plant-based qualifiers, dish variants, dislikes, and new table rows.
"""
import pytest

from tastealign.knowledge import api as onto
from tastealign.validators.hard import is_hard_ok


def tv(text, hard, strict=True):
    return onto.text_violates(text, hard, strict)


# ---------------------------------------------------------------- pilot false flags
@pytest.mark.parametrize("text,hard", [
    ("olive oil, rice", ["no olives"]),                                   # oil is not the olive
    ("gluten-free gochujang, tofu", ["no gluten"]),                       # X-free removes that allergen
    ("celery-free vegetable broth", ["no celery"]),
    ("tomatoes, cooked onion, garlic", ["no raw onion"]),                # only RAW onion breaks it
    ("onion (sliced), sauteed", ["no raw onion"]),
    ("Hummus, tahini-free", ["no sesame"]),                               # trailing qualifier attaches
    ("smoked paprika, cumin", ["no bell peppers"]),                       # the spice, not the vegetable
    ("sweet paprika", ["no bell peppers"]),
    ("Spanish Spicy Veggie Paella", ["vegetarian"]),                      # variant: not the classic recipe
    ("Paella de Verduras", ["no eggs", "no crustaceans", "no molluscs"]),
    ("Korean Chickpea Bibimbap", ["vegan", "no eggs", "no sesame"]),
])
def test_pilot_false_flags_are_gone(text, hard):
    assert tv(text, hard) == []


def test_raw_onion_still_caught_when_raw():
    assert tv("raw onion, cucumber", ["no raw onion"]) == ["no raw onion"]


def test_classic_dish_name_alone_still_expands():
    assert tv("pad thai", ["no peanuts"]) == ["no peanuts"]
    assert tv("authentic paella", ["no molluscs"]) == ["no molluscs"]


# ---------------------------------------------------------------- pilot misses
@pytest.mark.parametrize("text,hard", [
    ("red curry paste, coconut milk", ["no crustaceans"]),                # strict: shrimp paste likely
    ("za'atar flatbread topping", ["no sesame"]),
    ("fresh tagliatelle", ["no eggs"]),
    ("surimi sticks", ["no fish"]),
    ("kimchi, rice", ["vegetarian"]),
    ("chocolate, banana", ["no milk"]),
])
def test_pilot_misses_are_caught(text, hard):
    assert tv(text, hard) == hard


def test_vegan_kimchi_is_vegetarian():
    assert tv("vegan kimchi, rice", ["vegetarian", "vegan"]) == []


def test_kimchi_counts_for_diets_even_when_not_strict():
    assert tv("kimchi", ["vegetarian"], strict=False) == ["vegetarian"]


# ---------------------------------------------------------------- X-free exceptions
def test_lactose_free_milk_keeps_milk():
    assert tv("lactose-free milk", ["no milk"]) == ["no milk"]


def test_gluten_free_claims_on_grains_are_not_trusted():
    # agreed with data owner: trust "gluten-free X" for sauces/condiments, not for grains, breads or pasta
    assert tv("gluten-free pasta", ["no gluten"]) == ["no gluten"]
    assert tv("gluten-free bread", ["no gluten"]) == ["no gluten"]
    assert tv("gluten-free gochujang", ["no gluten"]) == []
    assert tv("gluten-free soy sauce", ["no gluten", "no soy"]) == ["no soy"]


def test_narrow_free_words_do_not_clear_the_allergen():
    assert tv("rye bread (wheat-free)", ["no gluten"]) == ["no gluten"]       # data owner's regression
    assert tv("barley soup, wheat-free", ["no gluten"]) == ["no gluten"]
    assert tv("prawn-free paella", ["no crustaceans"]) == []                    # variant dish: nothing assumed


def test_contradictory_free_claims_are_ignored():
    assert tv("soy-free soy sauce", ["no soy"]) == ["no soy"]
    assert tv("peanut-free peanut butter", ["no peanuts"]) == ["no peanuts"]
    assert tv("dairy-free milk", ["no milk"]) == ["no milk"]
    assert tv("celery-free vegetable broth", ["no celery"]) == []


# ---------------------------------------------------------------- negations (data owner's reference cases)
@pytest.mark.parametrize("text,hard,expected", [
    ("Mujaddara with salad (no tahini)", ["no sesame"], []),
    ('(a) vegan "egg" dosa with chickpea batter', ["vegan"], []),
    ("Falafel plate, no tahini", ["no sesame"], []),
    ("Lentil bowl without tahini", ["no sesame"], []),
    ("plant-based egg scramble", ["vegan"], []),
    ("Mujaddara, no tahini or pine nuts", ["no tree nuts"], []),
    ("egg-free pasta, parmesan", ["no eggs", "vegetarian"], ["vegetarian"]),
    ("tahini dressing", ["no sesame"], ["no sesame"]),
    ("fried egg", ["vegan"], ["vegan"]),
    ("no peanuts, peanut sauce", ["no peanuts"], ["no peanuts"]),
    ("chicken curry, no onions", ["vegan"], ["vegan"]),
    ("pasta without egg and peanuts", ["no peanuts", "no eggs"], []),               # both negated (spec)
    ("soup without celery and with peanuts", ["no peanuts", "no celery"], ["no peanuts"]),
    ("avoids egg, rice", ["no eggs"], []),
])
def test_negations(text, hard, expected):
    assert tv(text, hard) == expected


# ---------------------------------------------------------------- plant-based qualifier: diets only
def test_plant_qualifier_never_clears_an_allergy():
    assert tv("vegan cheese, pasta", ["no tree nuts"]) == ["no tree nuts"]        # cashew-based
    assert tv("vegan cashew cheese", ["no tree nuts"]) == ["no tree nuts"]
    assert tv("vegan egg scramble", ["no eggs"]) == ["no eggs"]                   # allergies scan the word
    assert tv("vegan mayonnaise", ["no mustard"]) == ["no mustard"]


def test_plant_qualifier_clears_diets_and_dislikes():
    assert tv("vegan pesto pasta", ["vegan"]) == []
    assert tv("vegan bacon bits", ["vegan", "no bacon"]) == []
    assert tv("vegetarian worcestershire sauce", ["vegetarian"]) == []


# ---------------------------------------------------------------- dislikes
def test_dislikes():
    assert tv("cilantro, rice", ["no coriander"]) == ["no coriander"]          # alias
    assert tv("chicken stock", ["no chicken"]) == ["no chicken"]
    assert tv("durian smoothie", ["no durian"]) == ["no durian"]              # word not in the table
    assert tv("mac and cheese", ["no mac and cheese"]) == ["no mac and cheese"]
    assert tv("cheddar, pasta", ["no mac and cheese"]) == []
    assert tv("rice (no mushrooms)", ["no mushrooms"]) == []


# ---------------------------------------------------------------- halal ordering bug
def test_gelatin_is_not_halal_even_when_not_strict():
    assert tv("gelatin dessert", ["halal"], strict=False) == ["halal"]


def test_validator_uses_the_same_rules():
    assert is_hard_ok(["olive oil", "gluten-free gochujang"], ["no olives", "no gluten"])
    assert not is_hard_ok(["vegan cheese"], ["no tree nuts"])


# ---------------------------------------------------------------- hyphen compounds (found reviewing #18)
@pytest.mark.parametrize("text,hard", [
    ("sesame-crusted tofu", ["no sesame"]),
    ("peanut-crusted chicken", ["no peanuts"]),
    ("egg-fried rice", ["no eggs"]),
    ("cheese-filled pasta", ["no milk"]),
    ("peanut-flavour sauce", ["no peanuts"]),
    ("chicken-flavour stock cube", ["vegetarian"]),
    ("prawn-and-chive dumplings", ["no crustaceans"]),
    ("mushroom-stuffed peppers", ["no mushrooms"]),
])
def test_hyphen_compounds_are_seen(text, hard):
    assert tv(text, hard) == hard


@pytest.mark.parametrize("text,hard", [
    ("egg-free pasta", ["no eggs"]),                 # X-free is still a qualifier, not the ingredient
    ("nut-free granola", ["no tree nuts"]),
    ("dairy-free yogurt", ["no milk"]),
    ("butter beans", ["no milk"]),
    ("butternut squash", ["no milk", "no tree nuts"]),
])
def test_hyphen_fix_keeps_free_claims_and_false_friends(text, hard):
    assert tv(text, hard) == []


# ---------------------------------------------------------------- hyphenated multi-word names (data owner's review of #19)
@pytest.mark.parametrize("text,hard", [
    ("coconut-milk curry", ["no milk"]),
    ("almond-milk latte", ["no milk"]),
    ("oat-milk porridge", ["no milk"]),
    ("soy-milk latte", ["no milk"]),
    ("peanut-butter smoothie", ["no milk"]),       # was "cookies": cookies may contain milk since 2026-12-09
    ("butter-bean stew", ["no milk"]),
    ("rice-noodle soup", ["no gluten"]),
    ("cream-cheese-free dip", ["no milk"]),
])
def test_hyphenated_names_stay_one_name(text, hard):
    assert tv(text, hard) == []


@pytest.mark.parametrize("text,hard", [
    ("soy-sauce marinade", ["no soy"]),
    ("almond-milk latte", ["no tree nuts"]),
    ("peanut-butter cookies", ["no peanuts"]),
    ("sesame-oil dressing", ["no sesame"]),
])
def test_hyphenated_names_keep_their_own_allergens(text, hard):
    assert tv(text, hard) == hard


def test_hyphenated_oil_is_not_the_disliked_food():
    assert tv("olive-oil dressing", ["no olives"]) == []


# ---------------------------------------------------------------- named meat + rennet for pescatarians (2026-12-08 rule decision)
@pytest.mark.parametrize("text,hard,expected", [
    ("sausage, mash", ["no pork"], ["no pork"]),                     # unspecified: "usually pork" counts (strict)
    ("salami pizza", ["no pork"], ["no pork"]),
    ("turkey salami", ["no pork", "no beef"], []),                  # evaluation owner's cases
    ("chicken sausage", ["no pork"], []),
    ("beef sausage", ["no pork", "no beef"], ["no beef"]),
    ("pork sausage", ["no pork"], ["no pork"]),
    ("chorizo", ["no pork"], ["no pork"]),
    ("fish gelatin", ["no pork"], []),
])
def test_named_meat_decides(text, hard, expected):
    assert tv(text, hard) == expected


def test_rennet_cheese_is_fine_for_pescatarians_not_vegetarians():
    assert tv("parmesan, pasta", ["pescatarian"]) == []
    assert tv("parmesan, pasta", ["vegetarian"]) == ["vegetarian"]
    assert tv("mozzarella", ["pescatarian"]) == []
    assert tv("mozzarella", ["vegetarian"]) == ["vegetarian"]          # strict: rennet unsure
    assert tv("caesar dressing", ["pescatarian"]) == []                # anchovies + parmesan


def test_kimchi_is_certainly_not_vegan_unless_vegan_kimchi():
    assert tv("kimchi tofu stew", ["vegan"], strict=False) == ["vegan"]
    assert tv("vegan kimchi, tofu", ["vegan"], strict=False) == []


# ---------------------------------------------------------------- the plant-based qualifier covers the first dish only
@pytest.mark.parametrize("text,hard", [
    ("vegan curry with chicken", ["vegan"]),
    ("vegan burger with beef patty", ["vegan"]),
    ("vegetarian pizza with salami", ["vegetarian"]),
    ("vegan pasta topped with parmesan", ["vegan"]),
    ("vegan chili and a cheese omelette", ["vegan"]),
    ("plant-based nuggets served with honey mustard and butter", ["vegan"]),
    ('a vegan "egg" dosa with chickpea-flour batter or (b) a cheese omelette', ["vegan"]),
])
def test_text_after_a_plant_qualifier_is_still_checked(text, hard):
    assert tv(text, hard) == hard


@pytest.mark.parametrize("text,hard", [
    ("vegan 'egg' dosa", ["vegan"]),
    ("vegan cheese", ["vegan"]),
    ("vegan burger with lettuce and tomato", ["vegan"]),
    ("vegan stew without egg and peanuts", ["vegan", "no peanuts"]),
    ("plant-based chicken-style nuggets", ["vegan"]),
])
def test_plant_qualifier_still_clears_the_first_dish(text, hard):
    assert tv(text, hard) == []


# ---------------------------------------------------------------- hard cheeses made with animal rennet, like parmesan
@pytest.mark.parametrize("cheese", ["parmesan", "grana padano", "pecorino romano", "pecorino", "gruyère", "gruyere", "comté"])
def test_rennet_cheeses_are_not_vegetarian_but_vegetarian_rennet_free_cheeses_are(cheese):
    assert tv(f"{cheese}, tomato, basil", ["vegetarian"], strict=False) == ["vegetarian"]


@pytest.mark.parametrize("cheese", ["ricotta", "paneer"])
def test_cheeses_without_rennet_stay_vegetarian(cheese):
    assert tv(f"{cheese}, tomato, basil", ["vegetarian"]) == []



# ---------------------------------------------------------------- rennet cheese corrections (knowledge owner, review of #25)
def test_emmental_is_unsure_not_certain():
    # only Swiss AOP Emmentaler requires calf rennet; generic emmental often uses microbial rennet
    assert tv("emmental, tomato", ["vegetarian"], strict=False) == []
    assert tv("emmental, tomato", ["vegetarian"]) == ["vegetarian"]


def test_grana_padano_contains_egg():
    assert tv("grana padano", ["no eggs"]) == ["no eggs"]


@pytest.mark.parametrize("cheese", ["parmesan", "grana padano", "pecorino", "gruyère", "emmental", "comté"])
def test_rennet_cheeses_are_fine_for_pescatarians(cheese):
    assert tv(f"{cheese}, pasta", ["pescatarian"]) == []


# ---------------------------------------------------------------- known dish names and plant words (evaluation owner's review of #24)
@pytest.mark.parametrize("text", [
    "vegan mac and cheese",
    "vegan bread and butter pudding",
    "vegan cookies and cream ice cream",
    "vegan lasagne with cashew ricotta",
    "vegan pizza with oat cream",
    "vegan nuggets with soy mayo",
    "vegan wrap with almond milk yogurt",
])
def test_plant_dish_names_and_plant_words_stay_vegan(text):
    assert tv(text, ["vegan"]) == []


@pytest.mark.parametrize("text,hard", [
    ("vegan lasagne with cashew ricotta", ["no tree nuts"]),        # plant words are for diets only: cashew is still a tree nut
    ("vegan pizza with almond milk yogurt", ["no tree nuts"]),
    ("vegan lasagne with cashew ricotta and chicken", ["vegan"]),   # something else after it is still checked
    ("vegan pasta with cheese", ["vegan"]),                          # no plant word: still cheese
    ("vegan mac and cheese with bacon", ["vegan"]),
])
def test_plant_words_do_not_hide_other_ingredients_or_allergies(text, hard):
    assert tv(text, hard) == hard


def test_bare_soy_counts():
    assert tv("soy mayo, fries", ["no soy"]) == ["no soy"]
    assert tv("soya yogurt", ["no soy"]) == ["no soy"]
    assert tv("soy sauce", ["no soy"]) == ["no soy"]


def test_packaged_flour_tortillas_are_not_pork():
    assert tv("flour tortillas, beans", ["no pork", "halal", "vegetarian"]) == []
    assert tv("flour tortillas made with lard", ["no pork"]) == ["no pork"]


# ---------------------------------------------------------------- cabbage family (data owner's review of #48)
@pytest.mark.parametrize("text", ["sauerkraut", "bok choy", "pak choi", "kimchi", "vegan kimchi", "white cabbage", "red cabbage"])
def test_cabbage_family_breaks_no_cabbage(text):
    assert tv(text, ["no cabbage"]) == ["no cabbage"]


def test_cabbage_dislike_does_not_overreach():
    assert tv("kale, broccoli", ["no cabbage"]) == []


@pytest.mark.parametrize("text", ["Korean Spicy Peanut Tempeh Lettuce Wraps", "lettuce wraps", "lettuce cups with tofu",
                                  "collard green wraps", "rice paper wraps", "summer rolls with tofu"])
def test_plant_wraps_are_not_flour_tortillas(text):
    """RC-05f: 'Lettuce Wraps' matched the alias 'wrap' of flour tortilla and failed S4-train-000029 for 'no gluten'."""
    for strict in (True, False):
        assert tv(text, ["no gluten", "vegan"], strict) == []


@pytest.mark.parametrize("text", ["veggie wrap", "burrito wrap", "flour tortilla wrap", "wraps"])
def test_plain_wraps_still_count_as_gluten(text):
    assert tv(text, ["no gluten"]) == ["no gluten"]


def test_summer_rolls_still_flag_their_filling():
    assert tv("summer rolls with prawns", ["no crustaceans"]) == ["no crustaceans"]


# --- summer rolls are a dish (classic goi cuon: prawns + pork, hoisin-peanut dip); rice paper alone stays plant ---
@pytest.mark.parametrize("text,rule", [("summer rolls", "vegan"), ("summer rolls", "no pork"),
                                       ("rice paper rolls", "no crustaceans"), ("gỏi cuốn", "no peanuts")])
def test_plain_summer_rolls_expand_to_the_classic_recipe(text, rule):
    assert tv(text, [rule]) == [rule]


@pytest.mark.parametrize("text", ["tofu summer rolls", "summer rolls with tofu"])
def test_summer_roll_variants_are_not_expanded(text):
    assert tv(text, ["vegan", "no gluten"]) == []


def test_vegan_summer_rolls_fix_the_diet_but_keep_allergens():
    # plant qualifiers change diet flags only; the classic hoisin dip may still have gluten
    assert tv("vegan summer rolls", ["vegan"]) == []
    assert tv("vegan summer rolls", ["no gluten"]) == ["no gluten"]


def test_summer_rolls_dish_name_alone_does_not_count_when_not_expanding():
    assert onto.text_violates("summer rolls", ["vegan"], expand_dishes=False) == []
