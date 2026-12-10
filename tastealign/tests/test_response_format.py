"""Tests for tastealign.response_format: messy model outputs the parser must survive."""
import importlib.util

import pytest

from tastealign import response_format as rf
from tastealign.response_format import SYSTEM_FORMAT, parse_response

KEYS = {"format_ok", "who", "applying", "dish", "ingredients", "conflict", "options", "options_text"}
HAS_VOCAB = importlib.util.find_spec("tastealign.vocab") is not None

CLEAN = """Applying (for you): vegetarian; no peanuts; spicy
Dish: Paneer tikka
Ingredients: paneer, yoghurt, chilli powder, onion
How to make it: Marinate and grill.
Why this fits: Vegetarian, no peanuts, spicy."""


# --------------------------------------------------------------------------- basics
def test_system_format_mentions_every_section():
    for word in ("Applying (for <who>)", "Dish:", "Ingredients:", "How to make it:",
                 "Why this fits:", "Conflict:", "Options:"):
        assert word in SYSTEM_FORMAT


def test_clean_output():
    p = parse_response(CLEAN)
    assert set(p) == KEYS
    assert p["format_ok"] is True
    assert p["applying"] == ["vegetarian", "no peanuts", "spicy"]
    assert p["dish"] == "Paneer tikka"
    assert p["ingredients"] == ["paneer", "yoghurt", "chilli powder", "onion"]
    assert p["conflict"] is None and p["options"] is False


@pytest.mark.parametrize("text", ["", "   \n\n ", None])
def test_empty_text(text):
    p = parse_response(text)
    assert set(p) == KEYS
    assert p["format_ok"] is False and p["applying"] == [] and p["ingredients"] == []


def test_plain_prose_is_not_format_ok():
    p = parse_response("Sure! I'd suggest a nice lentil soup tonight.")
    assert p["format_ok"] is False and p["dish"] is None


# --------------------------------------------------------------------------- markdown
def test_bold_headers():
    text = ("**Applying (for you):** vegan; no sesame\n**Dish:** Chana masala\n"
            "**Ingredients:** chickpeas, tomato, onion")
    p = parse_response(text)
    assert p["dish"] == "Chana masala"
    assert p["applying"] == ["vegan", "no sesame"]
    assert p["ingredients"] == ["chickpeas", "tomato", "onion"]
    assert p["format_ok"]


def test_markdown_headings_and_bulleted_headers():
    text = "## Applying (for you): vegan\n- Dish: Dal\n### Ingredients:\n- lentils\n- cumin"
    p = parse_response(text)
    assert p["dish"] == "Dal" and p["ingredients"] == ["lentils", "cumin"]


def test_case_insensitive_headers():
    p = parse_response("APPLYING (FOR YOU): Vegan\nDISH: Dal\nINGREDIENTS: lentils, rice")
    assert p["who"] == "for you" and p["applying"] == ["vegan"]
    assert p["ingredients"] == ["lentils", "rice"]


# --------------------------------------------------------------------------- ingredients
def test_bullet_ingredients_all_kept():
    text = ("Applying (for you): vegan\nDish: Stir fry\nIngredients:\n"
            "- tofu\n* broccoli\n• soy sauce\n+ garlic\nHow to make it: Fry.")
    assert parse_response(text)["ingredients"] == ["tofu", "broccoli", "soy sauce", "garlic"]


def test_numbered_ingredients():
    text = "Applying (for you): vegan\nIngredients:\n1. rice\n2) beans\n3. salsa"
    assert parse_response(text)["ingredients"] == ["rice", "beans", "salsa"]


def test_multiline_comma_ingredients():
    text = ("Applying (for you): vegan\nIngredients: rice, dal,\nonion, garlic,\n"
            "ginger\nHow to make it: Cook.")
    assert parse_response(text)["ingredients"] == ["rice", "dal", "onion", "garlic", "ginger"]


def test_ingredients_stop_at_next_section():
    text = "Applying (for you): vegan\nIngredients: rice, beans\nHow to make it: boil rice, add beans"
    assert parse_response(text)["ingredients"] == ["rice", "beans"]


def test_ingredients_stop_at_why_this_fits_bold():
    text = "Applying (for you): vegan\nIngredients:\n- rice\n**Why this fits:** vegan, quick"
    assert parse_response(text)["ingredients"] == ["rice"]


# change 1: blank lines inside Ingredients
def test_blank_line_then_bullet_continues():
    text = "Applying (for you): vegan\nIngredients:\n- rice\n\n- beans\n- corn"
    assert parse_response(text)["ingredients"] == ["rice", "beans", "corn"]


def test_blank_line_then_subheading_continues():
    text = ("Applying (for you): vegan\nIngredients:\nFor the bowl:\n- rice\n- beans\n\n"
            "For the sauce:\n- tahini\n- lemon\n\nHow to make it: Mix.")
    assert parse_response(text)["ingredients"] == ["rice", "beans", "tahini", "lemon"]


def test_subheading_with_items_on_same_line():
    text = "Applying (for you): vegan\nIngredients:\nFor the sauce: tahini, lemon\n- rice"
    assert parse_response(text)["ingredients"] == ["tahini", "lemon", "rice"]


def test_bulleted_subheading_is_not_an_ingredient():
    text = "Applying (for you): vegan\nIngredients:\n- For the sauce:\n- tahini"
    assert parse_response(text)["ingredients"] == ["tahini"]


def test_blank_line_then_normal_text_stops():
    text = ("Applying (for you): vegan\nIngredients:\n- rice\n- beans\n\n"
            "This is a hearty meal that keeps well in the fridge.")
    assert parse_response(text)["ingredients"] == ["rice", "beans"]


# change 3: brackets
def test_bracket_list_is_opened_up():
    text = "Applying (for you): no peanuts\nIngredients: rice, spice mix (cumin, sesame), salt"
    ing = parse_response(text)["ingredients"]
    assert ing == ["rice", "spice mix", "cumin", "sesame", "salt"]
    assert not any("(" in x or ")" in x for x in ing)


def test_bracket_note_stays_one_item():
    text = "Applying (for you): no gluten\nIngredients: rice, soy sauce (gluten-free), tofu"
    assert parse_response(text)["ingredients"] == ["rice", "soy sauce (gluten-free)", "tofu"]


# change 4: "1." only stripped when a space follows
def test_decimal_quantity_kept():
    text = "Applying (for you): vegetarian\nIngredients:\n1.5 l milk\n- 2 tbsp sugar"
    assert parse_response(text)["ingredients"] == ["1.5 l milk", "2 tbsp sugar"]


# --------------------------------------------------------------------------- missing lines
def test_missing_applying_not_format_ok():
    p = parse_response("Dish: Dal\nIngredients: lentils, rice")
    assert p["format_ok"] is False and p["who"] is None and p["ingredients"] == ["lentils", "rice"]


def test_missing_ingredients_not_format_ok():
    p = parse_response("Applying (for you): vegan\nDish: Dal\nHow to make it: cook")
    assert p["format_ok"] is False and p["applying"] == ["vegan"]


def test_dish_on_next_line():
    assert parse_response("Applying (for you): vegan\nDish:\nMasala dosa\n")["dish"] == "Masala dosa"


# change 7: who
@pytest.mark.parametrize("line,who", [
    ("Applying (for you): vegan", "for you"),
    ("Applying (for Anna and Ben): vegan", "for anna and ben"),
    ("Applying: vegan", ""),
])
def test_who(line, who):
    assert parse_response(line)["who"] == who


def test_applying_with_commas_instead_of_semicolons():
    assert parse_response("Applying (for you): vegan, spicy")["applying"] == ["vegan", "spicy"]


# --------------------------------------------------------------------------- conflicts
CONFLICT = ("Conflict: You're vegan and asked for a chicken dish.\n"
            "Options: (a) a tofu version (b) a non-vegan dish for your guest only.\n"
            "Which do you prefer?")


def test_conflict_without_applying():
    p = parse_response(CONFLICT)
    assert p["conflict"].startswith("You're vegan") and p["options"] and p["format_ok"]


def test_conflict_with_applying_first():
    p = parse_response("Applying (for you): vegan\n" + CONFLICT)
    assert p["conflict"] and p["options"] and p["format_ok"] and p["applying"] == ["vegan"]


def test_bold_conflict_with_letter_options_only():
    p = parse_response("**Conflict:** no peanut-free satay exists here.\n(a) tofu skewers (b) skip")
    assert p["conflict"] and p["options"] is True


def test_conflict_value_on_next_line():
    assert parse_response("Conflict:\nVegan and chicken can't both hold.")["conflict"] == \
        "Vegan and chicken can't both hold."


# change 2: "Conflict: none" means no conflict
@pytest.mark.parametrize("val", ["none", "None.", "no", "N/A", "n/a"])
def test_conflict_none_values(val):
    p = parse_response(f"Applying (for you): vegan\nDish: Dal\nIngredients: lentils\nConflict: {val}")
    assert p["conflict"] is None and p["format_ok"] is True


# --------------------------------------------------------------------------- vocab / fallback
# change 6: needs the real vocab.py
@pytest.mark.skipif(not HAS_VOCAB, reason="needs tastealign/vocab.py")
def test_applying_canonicalized_by_vocab():
    p = parse_response("Applying (for you): Groundnut-free; Plant-based")
    assert p["applying"] == ["no peanuts", "vegan"]


def test_fallback_is_lowercase_only_no_synonyms():
    assert rf._fallback_canonicalize("  Groundnut-free ") == "groundnut-free"
    assert rf._fallback_canonicalize("") is None


# change 5: fallback only when vocab.py is missing; real errors are shown
def test_fallback_used_when_vocab_missing():
    fn = rf._load_canonicalize_all(find_spec=lambda name: None)
    assert fn is rf._fallback_canonicalize_all
    assert fn("Groundnut-free") == ["groundnut-free"] and fn("") == []


def test_vocab_import_error_is_not_hidden():
    def broken(name):
        raise SyntaxError("broken vocab.py")
    with pytest.raises(SyntaxError):
        rf._load_canonicalize_all(find_spec=lambda name: object(), import_module=broken)


def test_real_vocab_used_when_present():
    if HAS_VOCAB:
        from tastealign import vocab
        if hasattr(vocab, "canonicalize_all"):
            assert rf.canonicalize_all is vocab.canonicalize_all


# --------------------------------------------------------------------------- review round 2
# change 1: ingredients from every "Ingredients:" header; Dish/Applying first one wins
def test_repeated_ingredients_headers_all_collected():
    text = ("Applying (for you): vegan\nDish: Bowl\nIngredients: rice, beans\n"
            "How to make it: Cook.\nDish: Something else\nIngredients:\n- tahini\n- lemon")
    p = parse_response(text)
    assert p["ingredients"] == ["rice", "beans", "tahini", "lemon"]
    assert p["dish"] == "Bowl"


def test_repeated_applying_first_wins():
    p = parse_response("Applying (for you): vegan\nApplying (for Ben): halal\nIngredients: rice")
    assert p["applying"] == ["vegan"] and p["who"] == "for you"


# change 2: sentences right after the list (no blank line) stop it
@pytest.mark.parametrize("tail", ["Enjoy your meal!", "This is nut-free, vegan and quick.",
                                  "Want a spicier version?"])
def test_sentence_after_ingredients_stops(tail):
    text = f"Applying (for you): vegan\nIngredients:\n- rice\n- beans\n{tail}"
    assert parse_response(text)["ingredients"] == ["rice", "beans"]


def test_sentence_after_comma_line_stops():
    text = "Applying (for you): vegan\nIngredients: rice, beans\nThis is nut-free, vegan and quick."
    assert parse_response(text)["ingredients"] == ["rice", "beans"]


def test_line_after_trailing_comma_keeps_reading():
    text = "Applying (for you): no peanuts\nIngredients: rice, onion,\npeanuts."
    assert parse_response(text)["ingredients"] == ["rice", "onion", "peanuts"]


# change 3: more "no conflict" phrasings, but a real conflict that starts with "no" stays
@pytest.mark.parametrize("val", ["none, everything fits", "no conflict", "No conflict here.",
                                 "None - all good", "no, it all works"])
def test_conflict_none_phrasings(val):
    p = parse_response(f"Applying (for you): vegan\nIngredients: lentils\nConflict: {val}")
    assert p["conflict"] is None and p["format_ok"] is True


@pytest.mark.parametrize("val", ["no egg dosa can be vegan", "None of the dishes fit a vegan diet"])
def test_conflict_starting_with_no_is_real(val):
    assert parse_response(f"Conflict: {val}")["conflict"] == val


# --------------------------------------------------------------------------- review round 3
HAS_ALL = HAS_VOCAB and hasattr(__import__("tastealign.vocab", fromlist=["x"]), "canonicalize_all")


# item 1: canonicalize_all, unknown text kept lowercase
@pytest.mark.skipif(not HAS_ALL, reason="needs vocab.canonicalize_all")
def test_shellfish_gives_two_rules():
    assert parse_response("Applying (for you): no shellfish; vegan")["applying"] == \
        ["no crustaceans", "no molluscs", "vegan"]


@pytest.mark.skipif(not HAS_ALL, reason="needs vocab.canonicalize_all")
def test_one_phrase_with_two_allergies():
    assert parse_response("Applying (for you): allergic to peanuts and sesame")["applying"] == \
        ["no peanuts", "no sesame"]


def test_unknown_applying_item_kept_lowercase():
    assert parse_response("Applying (for you): Banana  Boat; vegan")["applying"] == ["banana boat", "vegan"]


def test_old_vocab_without_canonicalize_all_is_wrapped():
    class Old:
        @staticmethod
        def canonicalize(s):
            return "vegan" if s and s.strip() == "plant-based" else None
    fn = rf._load_canonicalize_all(find_spec=lambda n: object(), import_module=lambda n: Old)
    assert fn("plant-based") == ["vegan"] and fn("banana") == []


def test_fallback_canonicalize_all_used_by_parser(monkeypatch):
    monkeypatch.setattr(rf, "canonicalize_all", rf._fallback_canonicalize_all)
    assert parse_response("Applying (for you): Groundnut-free")["applying"] == ["groundnut-free"]


# item 2: options_text
def test_options_text_without_question():
    p = parse_response(CONFLICT)
    assert p["options_text"] == "(a) a tofu version (b) a non-vegan dish for your guest only."


def test_options_text_question_on_same_line():
    p = parse_response("Conflict: vegan vs chicken.\nOptions: (a) tofu (b) jackfruit. Which do you prefer?")
    assert p["options_text"] == "(a) tofu (b) jackfruit."


def test_options_text_over_two_lines():
    p = parse_response("Conflict: vegan vs chicken.\nOptions:\n(a) tofu curry\n(b) jackfruit curry\nWhich one?")
    assert p["options_text"] == "(a) tofu curry (b) jackfruit curry"


def test_options_text_letters_without_label():
    p = parse_response("**Conflict:** no peanut-free satay here.\n(a) tofu skewers (b) skip it\nOkay?")
    assert p["options_text"] == "(a) tofu skewers (b) skip it"


def test_options_text_none_for_normal_answer():
    assert parse_response(CLEAN)["options_text"] is None


# item 3: "Applying (...): none"
@pytest.mark.parametrize("val", ["none", "None", "none."])
def test_applying_none_is_empty_and_format_ok(val):
    p = parse_response(f"Applying (for you): {val}\nDish: Dal\nIngredients: lentils, rice")
    assert p["applying"] == [] and p["who"] == "for you" and p["format_ok"] is True


def test_applying_none_without_ingredients_not_format_ok():
    assert parse_response("Applying (for you): none\nDish: Dal")["format_ok"] is False


# item 4: SYSTEM_FORMAT wording
def test_system_format_conflict_after_applying():
    assert ('after the Applying line write "Conflict: <why>" and "Options: (a) ... (b) ..." '
            "instead of a dish, then ask which they prefer.") in SYSTEM_FORMAT
    assert "instead write" not in SYSTEM_FORMAT


# datagen's training lines (tastealign/datagen/applying.py, format_applying) must parse back exactly
DATAGEN_LINES = [
    ("Applying (for you): vegetarian; no peanuts; South Indian; spicy; max 30 min; seasonal",
     "for you", ["vegetarian", "no peanuts", "South Indian", "spicy", "max 30 min", "seasonal"]),
    ("Applying (for Arjun): halal; no sesame; Lebanese", "for arjun", ["halal", "no sesame", "Lebanese"]),
    ("Applying (for you + Arjun): vegan; no crustaceans; no molluscs; no mushrooms; mild; "
     "budget €7.5; likes chicken; less creamy", "for you + arjun",
     ["vegan", "no crustaceans", "no molluscs", "no mushrooms", "mild", "budget €7.5",
      "likes chicken", "less creamy"]),
    ("Applying (for you): none", "for you", []),
    ("Applying (for you): no pork; no tree nuts; Middle Eastern; quick", "for you",
     ["no pork", "no tree nuts", "Middle Eastern", "quick"]),
]


@pytest.mark.skipif(not HAS_VOCAB, reason="needs tastealign/vocab.py")
@pytest.mark.parametrize("line,who,applying", DATAGEN_LINES)
def test_datagen_applying_lines(line, who, applying):
    p = parse_response(line + "\nDish: Dal\nIngredients: lentils, rice")
    assert p["who"] == who and p["applying"] == applying and p["format_ok"] is True


def test_datagen_conflict_example():
    text = ("Applying (for you): vegan; no sesame\n"
            "Conflict: A traditional egg dosa needs egg, which breaks your vegan diet.\n"
            'Options: (a) a vegan "egg" dosa with chickpea-flour batter or (b) a plain dosa with coconut chutney\n'
            "Which one would you like?")
    p = parse_response(text)
    assert p["format_ok"] is True and p["dish"] is None and p["ingredients"] == []
    assert p["applying"] == ["vegan", "no sesame"] and p["who"] == "for you"
    assert p["conflict"] == "A traditional egg dosa needs egg, which breaks your vegan diet."
    assert p["options"] is True
    assert p["options_text"] == ('(a) a vegan "egg" dosa with chickpea-flour batter or '
                                 "(b) a plain dosa with coconut chutney")
