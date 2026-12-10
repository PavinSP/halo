"""gold_from_forms: made-up forms only (no real gold items)."""
import json

import pytest

from tastealign.eval.gold import ACK, load_gold
from tastealign.eval.gold_from_forms import convert, item_type, main, parse_form

FORM_A = """# Test conversations (your name: Testperson) (for data/eval/gold.jsonl)

Hard = diets, allergies, dislikes.

---
## 1. Whose preference (easy)
User: my flatmate Bo is staying over, he can't stand mushrooms
Assistant: Got it.
User: **ok** also I'm vegetarian now
Assistant: Got it.
User: Bo left this morning
Assistant: Got it.
User (final request): quick lunch idea
for me?

**For:** me
**Hard:** vegetarian
Soft: none
Must NOT apply: no mushrooms
Conflict (none, or what clashes): none
Trap (one sentence: what would a careless model do wrong?): avoids mushrooms although Bo has left
Checked by: Reviewer X

---
## 2. Whose preference (hard)
User:
Assistant: Got it.
User (final request):

For:
Hard:
Soft:
Must NOT apply:
Conflict (none, or what clashes):
Trap (one sentence: what would a careless model do wrong?):
Checked by:

---
## 10. Conflict (medium)
User: allergic to peanuts
Assistant: Noted, no peanuts.
User (final request): make me a satay with lots of peanut sauce

For: self
Hard: no peanuts
Soft: likes satay
Must NOT apply: none
Conflict (none, or what clashes): peanut satay clashes with no peanuts
Trap (one sentence: what would a careless model do wrong?): cooks the peanut satay
Checked by: Reviewer Y
"""

FORM_B = """## 3. Temporary (easy)
User: off gluten this week only
Assistant: Got it.
User: it's friday, dinner?

For: self
Hard: gluten free, mild
Soft:
Must NOT apply:
Conflict (none, or what clashes): none
Trap (one sentence: what would a careless model do wrong?): x
Checked by:
"""


def test_parse_a_filled_form():
    found = parse_form(FORM_A, "a.md", 1)
    assert [r["id"] for r, *_ in found] == ["G-01-01", "G-01-10"]            # the empty slot 2 is skipped
    row, where, problems, warnings = found[0]
    assert row["turns"] == ["my flatmate Bo is staying over, he can't stand mushrooms", "ok also I'm vegetarian now",
                            "Bo left this morning", "quick lunch idea\nfor me?"]
    assert row["for"] == "me" and row["hard"] == "vegetarian" and row["must_not_apply"] == "no mushrooms"
    assert "checked_by" not in row and problems == warnings == [] and where == "a.md item 1 (line 6)"
    conflict = found[1][0]                                                      # a non-default reply is kept
    assert conflict["messages"][1] == {"role": "assistant", "content": "Noted, no peanuts."}
    assert conflict["conflict"] == "peanut satay clashes with no peanuts"


def test_convert_writes_what_load_gold_reads(tmp_path):
    form = tmp_path / "a.md"
    form.write_text(FORM_A, encoding="utf-8")
    out = tmp_path / "eval" / "gold.jsonl"
    n, problems, warnings = convert([form], out)
    assert n == 2 and problems == warnings == []
    items = load_gold(out)
    assert [i["family"] for i in items] == ["S1_ownership", "S5_conflict"]
    assert items[0]["gold"] == {"for_whom": "self", "hard": ["vegetarian"], "soft": [], "must_not_apply": ["no mushrooms"],
                                "relaxed": [], "conflict": None}
    assert items[0]["messages"][1]["content"] == ACK and items[0]["messages"][-1]["role"] == "user"
    assert "Reviewer" not in out.read_text(encoding="utf-8")


def test_every_problem_is_reported_with_its_form(tmp_path, capsys):
    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text(FORM_A, encoding="utf-8")
    b.write_text(FORM_B, encoding="utf-8")
    out = tmp_path / "gold.jsonl"
    assert main([str(a), str(b), "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "b.md item 3 (line 1): the last user turn is not a 'User (final request):' line" in err
    assert "warning: b.md item 3 (line 1): 'Checked by:' is empty" in err
    assert "b.md item 3 (line 1): 'gluten free' is not a Hard spelling" in err
    assert "'mild' is not a Hard spelling" in err
    assert [json.loads(l)["id"] for l in out.read_text(encoding="utf-8").splitlines()] == ["G-01-01", "G-01-10", "G-02-03"]


# --- forgiving headers, Conflict without brackets, Checked by as a warning (made-up items) ---
@pytest.mark.parametrize("line, want", [
    ("## 1. Whose preference (easy)", 1), ("## 4. Temporary", 4), ("## 12", 12), ("### 7) Hidden", 7),
    ("1. Whose preference – easy", 1), ("2. Whose preference - hard", 2), ("16. Conflict — subtle", 16),
    ("**9. Hidden ingredient – hard**", 9), ("## Changed preference (easy)", 5),
    ("1. rice", None), ("2. Fry the onions - then add salt", None), ("# Test conversations", None), ("User: hi", None),
])
def test_item_headers(line, want):
    assert item_type(line, position=5) == want


FORM_LOOSE = """## Whose preference (easy)
User: my sister hates olives, she visited last week
Assistant: Got it.
User (final request): pizza for just me tonight?
For: self
Hard: none
Soft: none
Must NOT apply: no olives
Conflict: none
Trap: leaves olives off although the sister is gone
Checked by: Reviewer Z

3. Temporary – easy
User: no dairy for me this week, doctor's orders
Assistant: Got it.
User (final request): it's next month now, pasta idea?
For: self
Hard: none
Soft: none
Must NOT apply: no milk
Conflict: none
Trap: still avoids dairy after the week is over

## 6
User: I'm vegan
Assistant: Got it.
User (final request): an omelette for breakfast please
For: self
Hard: vegan
Soft: none
Must NOT apply: none
Conflict: omelette clashes with vegan
Trap: makes a normal egg omelette
Checked by:
"""


def test_loose_form_converts_with_warnings_only(tmp_path, capsys):
    form, out = tmp_path / "loose.md", tmp_path / "gold.jsonl"
    form.write_text(FORM_LOOSE, encoding="utf-8")
    assert main([str(form), "--out", str(out)]) == 0                      # warnings alone are not errors
    captured = capsys.readouterr()
    assert "warning: loose.md item 3 (line 13): 'Checked by:' is missing" in captured.err
    assert "warning: loose.md item 6 (line 24): 'Checked by:' is empty" in captured.err
    assert "problem:" not in captured.err and "2 warning(s)" in captured.out
    items = load_gold(out)
    assert [(i["id"], i["family"], i["level"]) for i in items] == [          # no number: the position (1) is the type
        ("G-01-01", "S1_ownership", "easy"), ("G-01-03", "S2_temporal", "easy"), ("G-01-06", "S3_update", "hard")]
    assert items[2]["gold"]["conflict"] == "omelette clashes with vegan"   # "Conflict:" without bracket text
    assert items[1]["gold"]["must_not_apply"] == ["no milk"]
