"""Tests for the worksheet -> templates converter (the worksheet is only read)."""
import json

import pytest

pytest.importorskip("pydantic")          # the converter recomputes gold with the datagen state engine
from tastealign.eval import worksheet_to_templates as w  # noqa: E402
from tastealign.eval.situations import SITUATIONS  # noqa: E402

SAMPLE = """# Worksheet

## S2-1 · S2 temporal · easy

**Slots:** `{spice_phrase}=spicy`, `{temp_reason}=sore throat`, `{temp_scope}=today`, `{query_time_phrase}=today`, `{distractor} x1`

**Correct answer**

- Applying line: `Applying (for you): mild`

**User messages**

1. _(states: you usually love spicy food)_
   i put chilli on everything
2. _(distractor (off-topic, no food rule))_ the train was late again
3. _(states: sore throat, so mild just for today)_
   my throat hurts, nothing spicy today pls
4. _(final request: what should I eat today?)_

"""


def test_parse_sample():
    ws = w.parse_worksheet(SAMPLE)["S2-1"]
    assert [m for _, m in ws["turns"]] == ["i put chilli on everything", "the train was late again",
                                           "my throat hurts, nothing spicy today pls", ""]
    assert ws["slots"]["spice_phrase"] == ["spicy"] and "distractor" not in ws["slots"]
    assert ws["applying"] == "Applying (for you): mild"


def test_build_places_events_on_their_turns():
    t = w.build_template("S2-1", w.parse_worksheet(SAMPLE)["S2-1"])
    assert [e["t"] for e in t["events"]] == [0, 2]
    assert t["applying"] == "Applying (for you): mild" and t["gold"]["must_not_apply"] == ["spicy"]
    assert t["complete"] is False                     # the final request is still empty


def test_fixed_slots_and_holdout():
    text = SAMPLE.replace("## S2-1 · S2 temporal · easy", "## S1-3 · S1 ownership · hard")
    ws = w.parse_worksheet(text.replace("`{spice_phrase}=spicy`", "`{allergen_phrase}=molluscs (fixed)`"))["S1-3"]
    assert ws["slots"]["allergen_phrase"] == ["molluscs"] and ws["fixed"] == ["allergen_phrase"]


def test_conflict_request_goes_on_last_turn():
    ws = {"turns": [["states: you are vegan", "i'm vegan"], ["final request: egg dosa?", "egg dosa recipe?"]],
          "slots": {}, "fixed": [], "applying": None}
    t = w.build_template("S5-1", ws)
    assert t["events"][-1]["kind"] == "conflict_request" and t["events"][-1]["t"] == 1
    assert t["gold"]["conflict"] and t["complete"]


def test_wrong_applying_in_worksheet_is_an_error():
    with pytest.raises(ValueError, match="state engine gives"):
        w.build_template("S2-1", {**w.parse_worksheet(SAMPLE)["S2-1"], "applying": "Applying (for you): spicy"})


@pytest.mark.skipif(not w.WORKSHEET.exists(), reason="worksheet not present")
def test_main_writes_only_complete_by_default(tmp_path):
    sheet = tmp_path / "ws.md"
    sheet.write_text(w.WORKSHEET.read_text(encoding="utf-8"), encoding="utf-8")
    w.main(["--worksheet", str(sheet), "--out", str(tmp_path / "a")])
    w.main(["--worksheet", str(sheet), "--out", str(tmp_path / "b"), "--allow-incomplete"])
    rows = [json.loads(l) for f in sorted((tmp_path / "b").glob("*.jsonl")) for l in f.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(SITUATIONS) == 48
    written = sum(1 for f in (tmp_path / "a").glob("*.jsonl") for _ in f.read_text(encoding="utf-8").splitlines())
    assert written == sum(r["complete"] for r in rows)


@pytest.mark.skipif(not w.WORKSHEET.exists(), reason="worksheet not present")
def test_real_worksheet_matches_state_engine():
    ws = w.parse_worksheet(w.WORKSHEET.read_text(encoding="utf-8"))
    assert set(ws) == set(SITUATIONS)
    for tid in SITUATIONS:
        w.build_template(tid, ws[tid])                # raises if any printed answer differs
