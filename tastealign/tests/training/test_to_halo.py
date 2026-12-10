import json

from tastealign.schema import MasterRecord
from tastealign.training.to_halo import convert, to_pref, to_sft


def make_record() -> MasterRecord:
    return MasterRecord(
        id="example-1",
        family="S1_ownership",
        split="train",
        seed=42,
        generator_version="test-v1",
        persona={},
        events=[],
        query_time="today",
        gold_state={"for_whom": "self"},
        messages=[
            {"role": "system", "content": "Follow the stated preferences."},
            {"role": "user", "content": "Suggest a quick dinner."},
        ],
        chosen="Applying (for self): try vegetable pasta.",
        rejected=[
            {"text": "Suggest a meal for someone else.", "error_type": "F1_owner"},
            {"text": "Ignore the time limit.", "error_type": "F2_temp_ignored"},
        ],
    )


def test_to_sft_appends_chosen_answer() -> None:
    row = to_sft(make_record())

    assert row["messages"][-1] == {
        "role": "assistant",
        "content": "Applying (for self): try vegetable pasta.",
    }


def test_to_pref_makes_one_row_per_rejection() -> None:
    rows = list(to_pref(make_record()))

    assert len(rows) == 2
    assert rows[0]["prompt"][-1]["role"] == "user"
    assert rows[0]["chosen"][0]["content"].startswith("Applying")
    assert rows[0]["rejected"][0]["content"] == "Suggest a meal for someone else."
    assert rows[0]["error_type"] == "F1_owner"


def test_convert_writes_files_and_stats(tmp_path) -> None:
    record = make_record()
    master_path = tmp_path / "master.jsonl"
    master_path.write_text(record.model_dump_json() + "\n", encoding="utf-8")

    stats = convert(master_path, tmp_path / "out")

    assert stats["sft_rows"] == 1
    assert stats["pref_rows"] == 2
    assert stats["sft_rows_by_family"] == {"S1_ownership": 1}
    assert stats["pref_rows_by_error_type"] == {
        "F1_owner": 1,
        "F2_temp_ignored": 1,
    }

    sft_row = json.loads(
        (tmp_path / "out" / "sft_train.jsonl").read_text(encoding="utf-8")
    )
    assert sft_row["messages"][-1]["role"] == "assistant"


def test_sft_message_fields_are_content_then_role():
    """RC-07: Halo refused to concatenate (role, content) rows with UltraChat's (content, role) rows."""
    from types import SimpleNamespace

    from tastealign.training.to_halo import to_sft

    record = SimpleNamespace(id="x", family="S1_ownership", chosen="ok",
                             messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "u"}])
    assert [list(m) for m in to_sft(record)["messages"]] == [["content", "role"]] * 3
