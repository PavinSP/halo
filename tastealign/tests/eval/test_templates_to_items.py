"""Tests for templates -> items (made-up messages; the real worksheet is not used)."""
import json

import pytest

pytest.importorskip("pydantic")          # the correct answer is recomputed with the datagen state engine
from tastealign.eval import templates_to_items as ti  # noqa: E402
from tastealign.eval import worksheet_to_templates as w  # noqa: E402

S1_2 = """## S1-2 · S1 ownership · medium

**Slots:** `{diet_phrase}=pescatarian`, `{friend_name}=Arjun`, `{distractor} x2`

- Applying line: `Applying (for you + Arjun): pescatarian; halal; no mushrooms; South Indian; mild`

**User messages**

1. _(states: you are pescatarian + like spicy)_ i'm {diet_phrase}, and the spicier the better
2. _(distractor (off-topic, no food rule))_ exams are killing me
3. _(states: Arjun: halal, no mushrooms, South Indian, mild)_ {friend_name} eats halal, hates mushrooms, wants mild south indian
4. _(distractor (off-topic, no food rule))_ also it's raining again
5. _(final request: dinner for Arjun and me today?)_ what can {friend_name} and I cook tonight?
"""


def template(text=S1_2, tid="S1-2", **slots):
    t = w.build_template(tid, w.parse_worksheet(text)[tid])
    t["slots"].update({k: [v] for k, v in slots.items()})
    return t


def test_slots_filled_and_acks_between_messages():
    item = ti.make_item(template(), seed=0)
    roles = [m["role"] for m in item["messages"]]
    assert roles == ["user", "assistant"] * 4 + ["user"]
    assert all(m["content"] == "Got it." for m in item["messages"] if m["role"] == "assistant")
    assert item["messages"][0]["content"] == "i'm pescatarian, and the spicier the better"
    assert item["messages"][-1]["content"] == "what can Arjun and I cook tonight?"


def test_answer_recomputed_with_the_filled_name():
    item = ti.make_item(template(friend_name="Mira"), seed=0)
    assert "Mira" in item["messages"][-1]["content"]
    assert item["gold"]["for_whom"] == "self+friend:Mira"
    assert item["applying"].startswith("Applying (for you + Mira):")
    assert set(item["gold"]["hard"]) == {"pescatarian", "halal", "no mushrooms"}


def test_unfilled_slot_is_skipped():
    t = template(text=S1_2.replace("exams are killing me", "{distractor}"))
    items, skipped = ti.make_items([t], limit=10, seed=0)
    assert items == [] and "unfilled slot(s) ['distractor']" in skipped[0]


def test_incomplete_template_is_skipped():
    t = template(text=S1_2.replace("what can {friend_name} and I cook tonight?", ""))
    items, skipped = ti.make_items([t], limit=10, seed=0)
    assert items == [] and skipped == ["S1-2: incomplete"]


def test_limit_and_family_round_robin():
    a, b = template(), template()
    b = {**b, "tid": "S1-2b"}
    c = {**template(), "tid": "S5-x", "family": "S5_conflict"}
    items, _ = ti.make_items([a, b, c], limit=2, seed=0)
    assert [i["family"] for i in items] == ["S1_ownership", "S5_conflict"]


def test_main_writes_jsonl(tmp_path):
    folder = tmp_path / "templates"
    folder.mkdir()
    (folder / "S1_ownership.jsonl").write_text(json.dumps(template()) + "\n", encoding="utf-8")
    out = tmp_path / "items.jsonl"
    assert ti.main(["--templates", str(folder), "--out", str(out)]) == 0
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["id"] == "S1-2-s0" and rows[0]["messages"][-1]["role"] == "user"
