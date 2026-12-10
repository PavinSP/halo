"""Tests for the data-generator interface (tastealign/knowledge/api.py).

The first block repeats the checks of data owner's ontology_stub, so the stub can be swapped out.
"""
from tastealign.knowledge import api as onto


# ---------------------------------------------------------------- same behaviour as the stub
def test_stub_contract():
    assert "ghee" in onto.expand(["no milk"]) and "ghee" in onto.hidden_violators(["vegan"])
    assert "egg dosa" not in onto.expand(["vegan"])                  # dishes are not ingredients
    assert onto.violated("tahini", ["no sesame", "vegan"]) == ["no sesame"]
    assert onto.text_violates("tofu, coconut milk, soy sauce, oil", ["vegan", "no milk"]) == []
    assert onto.text_violates("tofu, oyster sauce, garlic", ["vegan"]) == ["vegan"]
    assert onto.text_violates("vegan oyster sauce, broccoli", ["vegan"]) == []
    assert onto.text_violates("butternut squash, eggplant, butter beans", ["vegan"]) == []
    assert onto.text_violates("ghee, rice", ["no milk"]) == ["no milk"]


def test_strict_is_the_default():
    # bread is labelled milk? (some loaves contain milk): unsafe when strict
    assert onto.text_violates("peanut butter, bread", ["no peanuts", "no milk"]) == ["no peanuts", "no milk"]
    assert onto.text_violates("peanut butter, bread", ["no peanuts", "no milk"], strict=False) == ["no peanuts"]
    assert onto.violated("cheese", ["vegetarian"]) == ["vegetarian"]          # rennet unsure
    assert onto.violated("cheese", ["vegetarian"], strict=False) == []


# ---------------------------------------------------------------- dishes
def test_dishes():
    assert "pad thai" in onto.DISHES and "egg dosa" in onto.DISHES
    assert onto.violated("pad thai", ["no peanuts", "vegetarian", "no eggs", "no shellfish", "halal"]) == \
        ["no peanuts", "vegetarian", "no eggs", "no shellfish"]
    assert onto.violated("butter chicken", ["vegetarian", "no milk", "no pork"]) == ["vegetarian", "no milk"]
    assert onto.violated("egg dosa", ["vegan"]) == ["vegan"]
    assert onto.violated("masala dosa", ["vegan", "no eggs"]) == []
    assert onto.violated("dal tadka", ["vegan"]) == ["vegan"]                  # hidden ghee
    assert onto.text_violates("rice, pad thai", ["no peanuts"]) == ["no peanuts"]


def test_unknown_item_is_not_a_violation():
    assert onto.violated("unicorn dust", ["vegan"]) == []


def test_hidden_violators():
    h = onto.hidden_violators(["no sesame"])
    assert "tahini" in h and "hummus" in h and "sesame seeds" not in h         # the name gives it away
    assert "fish sauce" in onto.hidden_violators(["vegetarian"])


def test_scan_tags():
    assert onto.scan_tags("ghee, rice") == {"milk", "animal"}
    assert onto.scan_tags("coconut milk, nutmeg") == set()
    assert {"pork", "meat", "animal"} <= onto.scan_tags("bacon")
    assert "alcohol_or_gelatin" in onto.scan_tags("beer")
