"""eval prompts: format / strong / fewshot. The few-shot records here are made up, not real training data."""
import json

import pytest

from tastealign.eval import prompts
from tastealign.response_format import SYSTEM_FORMAT


def test_format_is_the_contract_prompt():
    assert prompts.get_prompt("format") == SYSTEM_FORMAT


def test_strong_spells_out_the_rules_and_ends_with_the_format():
    s = prompts.get_prompt("strong")
    for rule in ("R1 Whose preference", "R2 Time limits", "R3 Latest wins", "R4 Hard beats soft", "R5 Conflicts",
                 "R6 Feedback is soft"):
        assert rule in s
    assert '"may contain"' in s
    assert "Every option must also respect ALL of their hard constraints" in s
    assert "salami, sausage, pepperoni and chorizo count as pork" in s
    assert "parmesan, pecorino and grana padano are not vegetarian" in s
    assert s.endswith(SYSTEM_FORMAT)


def test_unknown_prompt():
    with pytest.raises(ValueError, match="unknown prompt"):
        prompts.get_prompt("loud")


def _record(i, family, split="train"):
    return {"id": f"rec-{i:03d}", "family": family, "split": split, "seed": 1, "persona": {},
            "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": f"made-up question {i}"},
                         {"role": "assistant", "content": "Got it."}, {"role": "user", "content": "what now?"}],
            "chosen": f"Applying (for you): none\nDish: Made-up dish {i}\nIngredients: rice", "rejected": []}


RECORDS = [_record(5, "S1_ownership"), _record(2, "S5_conflict", split="val"), _record(9, "S5_conflict"),
           _record(1, "S1_ownership"), _record(3, "S4_hidden"), _record(4, "S2_temporal")]


def test_pick_fewshot_takes_train_records_from_different_families():
    picked = prompts.pick_fewshot(RECORDS)
    assert [(r["id"], r["family"]) for r in picked] == [("rec-009", "S5_conflict"), ("rec-001", "S1_ownership"),
                                                        ("rec-004", "S2_temporal")]           # rec-002 is val
    assert all(r["split"] == "train" for r in picked) and set(picked[0]) == {"id", "family", "split", "messages", "chosen"}
    with pytest.raises(ValueError, match="only 1 families"):
        prompts.pick_fewshot([_record(1, "S1_ownership"), _record(2, "S1_ownership")])


def test_fewshot_prompt_from_the_picked_file(tmp_path, capsys):
    train, out = tmp_path / "master_train.jsonl", tmp_path / "fewshot.jsonl"
    train.write_text("".join(json.dumps(r) + "\n" for r in RECORDS), encoding="utf-8")
    assert prompts.main(["pick-fewshot", "--train", str(train), "--out", str(out)]) == 0
    assert "wrote 3 examples" in capsys.readouterr().out
    s = prompts.get_prompt("fewshot", fewshot_file=out)
    assert s.startswith(prompts.strong_prompt())
    assert "Example 1:\nUser: made-up question 9\nAssistant: Got it.\nUser: what now?\nYour answer: Applying" in s
    assert "Example 3:" in s and "Example 4:" not in s and "sys" not in s.split("Example 1:")[1]


def test_fewshot_file_must_hold_three_train_records(tmp_path):
    bad = tmp_path / "fewshot.jsonl"
    bad.write_text("".join(json.dumps(_record(i, "S1_ownership", split="val")) + "\n" for i in range(3)), encoding="utf-8")
    with pytest.raises(ValueError, match="split 'train'"):
        prompts.get_prompt("fewshot", fewshot_file=bad)
    with pytest.raises(FileNotFoundError, match="pick-fewshot"):
        prompts.get_prompt("fewshot", fewshot_file=tmp_path / "missing.jsonl")
