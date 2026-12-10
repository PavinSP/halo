"""Tests for the gold-set loader (made-up rows; the real gold set is added later)."""
import json

import pytest

from tastealign.eval.gold import ACK, GoldError, load_gold, to_item

ROW = {"id": "G-01", "type": 1, "turns": ["my cousin's here till friday, he hates onions", "ugh the heating broke",
                                          "off dairy since october btw", "its saturday, what do i make for dinner"],
       "for": "self", "hard": ["no milk"], "soft": "none", "must_not_apply": ["no onions"], "conflict": "none",
       "trap": "still avoids onions after the cousin left"}


def test_row_to_item():
    it = to_item(ROW)
    assert it["family"] == "S1_ownership" and it["level"] == "easy"
    assert [m["role"] for m in it["messages"]] == ["user", "assistant"] * 3 + ["user"]
    assert it["messages"][1]["content"] == ACK
    assert it["gold"] == {"for_whom": "self", "hard": ["no milk"], "soft": [], "must_not_apply": ["no onions"],
                          "relaxed": [], "conflict": None}


def test_group_conflict_and_text_lists():
    it = to_item({**ROW, "type": 11, "for": "you + Lea and Arjun", "hard": "vegan; no peanuts",
                  "soft": "Thai, mild", "conflict": "pad thai with egg conflicts with vegan"})
    assert it["family"] == "S5_conflict" and it["level"] == "hard"
    assert it["gold"]["for_whom"] == "self+Lea+Arjun"
    assert it["gold"]["hard"] == ["vegan", "no peanuts"] and it["gold"]["soft"] == ["Thai", "mild"]
    assert it["gold"]["conflict"] == "pad thai with egg conflicts with vegan"


@pytest.mark.parametrize("change, message", [
    ({"type": 17}, "not 1-16"),
    ({"hard": ["no shellfish"]}, "crustaceans"),
    ({"hard": ["low carb"]}, "not a Hard spelling"),
    ({"soft": ["no garlic"]}, "looks like a Hard rule"),
    ({"turns": []}, "final request last"),
])
def test_bad_rows_are_reported(change, message):
    with pytest.raises(GoldError, match=message):
        to_item({**ROW, **change})


def test_load_reports_every_problem_with_line_numbers(tmp_path):
    p = tmp_path / "gold.jsonl"
    p.write_text("\n".join([json.dumps(ROW), "{bad", json.dumps({**ROW, "hard": ["low carb"]}), json.dumps(ROW)]),
                 encoding="utf-8")
    with pytest.raises(GoldError) as e:
        load_gold(p)
    assert "line 2: not JSON" in str(e.value) and "line 3:" in str(e.value) and "line 4: id 'G-01' used twice" in str(e.value)
    p.write_text(json.dumps(ROW) + "\n", encoding="utf-8")
    assert [i["id"] for i in load_gold(p)] == ["G-01"]


def test_missing_file_says_so(tmp_path):
    with pytest.raises(FileNotFoundError, match="not there yet"):
        load_gold(tmp_path / "gold.jsonl")


def test_loaded_items_run_through_the_scorer(tmp_path):
    from tastealign.eval.score import score_item
    r = score_item("Applying (for you): no milk\nDish: Dal\nIngredients: lentils, onion, rice", to_item(ROW)["gold"])
    assert r.passed
