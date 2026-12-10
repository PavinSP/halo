"""Focused tests for data-quality helpers used by the cleaning pipeline."""

from types import SimpleNamespace

from tastealign.quality.contamination import compare_sets
from tastealign.quality.dedup import deduplicate_records
from tastealign.quality.lengths import count_chosen_tokens, split_by_max_length
from tastealign.quality.pipeline import validator_gate
# These review helpers are checked by the kappa tests below.
from tastealign.quality.review_tool import cohens_kappa, kappa_from_csv


def _record(record_id, text):
    # Make a small conversation record for each helper test.
    return {
        "id": record_id,
        "messages": [{"role": "user", "content": text}],
        "chosen": "A simple answer.",
    }


def test_deduplicate_records_removes_exact_and_near_duplicates():
    # Cover normalized exact matches and similar conversations in one small batch.
    records = [
        _record("exact-first", "I want a quick dinner with beans and rice tonight after work because I am tired"),
        _record("exact-copy", "  I WANT a quick dinner with beans and rice tonight after work because I am tired  "),
        _record("near-copy", "I want a quick dinner with beans and rice tonight after work because I am hungry"),
        _record("different", "Please suggest a dessert with apples and cinnamon"),
    ]

    kept, duplicates = deduplicate_records(records, threshold=0.8)

    assert [record["id"] for record in kept] == ["exact-first", "different"]
    assert [(item["duplicate_id"], item["method"]) for item in duplicates] == [
        ("exact-copy", "exact"),
        ("near-copy", "near"),
    ]


class _FakeTokenizer:
    # Mimic return_dict=False by returning a plain sequence of token IDs.
    def apply_chat_template(self, conversation, tokenize, return_dict=False):
        assert tokenize is True
        assert return_dict is False
        return " ".join(message["content"] for message in conversation).split()


def test_count_chosen_tokens_counts_template_token_ids_from_fake_tokenizer():
    # Check that the rendered chat is counted as a plain list of token IDs.
    record = {
        "id": "one",
        "messages": [{"role": "user", "content": "Suggest dinner"}],
        "chosen": "Try lentil soup",
    }

    assert count_chosen_tokens(record, _FakeTokenizer()) == 5


def test_count_chosen_tokens_uses_longest_rejected_answer():
    # Check that an overlong rejected answer controls the record's length.
    record = {
        "id": "one",
        "messages": [{"role": "user", "content": "Suggest dinner"}],
        "chosen": "Soup",
        "rejected": [{"text": "Make a very long lentil soup tonight"}],
    }

    assert count_chosen_tokens(record, _FakeTokenizer()) == 9


def test_split_by_max_length_with_fake_tokenizer():
    # Check that the length gate uses the longest candidate answer.
    records = [
        {"id": "short", "messages": [{"role": "user", "content": "Hi"}], "chosen": "Soup"},
        {"id": "long", "messages": [{"role": "user", "content": "Suggest a dinner"}], "chosen": "Make lentil soup tonight"},
    ]

    kept, overlength = split_by_max_length(records, _FakeTokenizer(), max_length=6)

    assert [record["id"] for record in kept] == ["short"]
    assert overlength == [{"id": "long", "token_count": 7, "max_length": 6}]


def test_compare_sets_reports_exact_and_near_contamination():
    # A tiny overlap fixture proves exact and near matches are reported separately.
    text = "I want a quick dinner with beans and rice tonight after work because I am tired"
    near_text = "I want a quick dinner with beans and rice tonight after work because I am hungry"
    exact_train = _record("train-exact", text)
    exact_reference = _record("eval-exact", text)
    exact_result = compare_sets([exact_train], [exact_reference], "eval")
    assert exact_result["exact_pairs"] == [
        {"train_id": "train-exact", "reference_id": "eval-exact"}
    ]

    near_train = _record("train-near", near_text)
    near_reference = _record("eval-near", text)
    near_result = compare_sets([near_train], [near_reference], "eval")
    assert near_result["exact_overlap_count"] == 0
    assert near_result["near_overlap_count"] == 1
    assert near_result["near_pairs"][0]["train_id"] == "train-near"


def test_validator_gate_merges_checks_instead_of_replacing_them():
    # Preserve earlier checks while adding the shared validator's results.
    record = SimpleNamespace(
        id="record-1",
        rejected=[SimpleNamespace(text="bad answer")],
        checks={"earlier_check": "kept", "chosen_hard_ok": "stale"},
    )

    kept, dropped = validator_gate(
        [record],
        lambda _: {"chosen_hard_ok": True, "rejected_fail_as_intended": [True]},
    )

    assert kept == [record]
    assert dropped["no_valid_negative"] == 0
    assert record.checks == {
        "earlier_check": "kept",
        "chosen_hard_ok": True,
        "rejected_fail_as_intended": [True],
    }


def test_cohens_kappa_returns_known_value():
    # This label pair has 75% observed agreement and kappa 0.5.
    labels_a = ["good", "good", "bad", "bad"]
    labels_b = ["good", "bad", "bad", "bad"]

    assert cohens_kappa(labels_a, labels_b) == 0.5


def test_kappa_from_csv_uses_shared_non_skipped_records(tmp_path):
    # Match reviewers by record ID and ignore rows marked skip.
    labels_path = tmp_path / "review_labels.csv"
    labels_path.write_text(
        "record_id,family,label,reason,reviewer\n"
        "r1,S1,good,,A\n"
        "r2,S1,good,,A\n"
        "r3,S1,bad,,A\n"
        "r4,S1,bad,,A\n"
        "r1,S1,good,,B\n"
        "r2,S1,bad,,B\n"
        "r3,S1,bad,,B\n"
        "r4,S1,bad,,B\n"
        "skip-me,S1,skip,,A\n"
        "skip-me,S1,good,,B\n",
        encoding="utf-8",
    )

    result = kappa_from_csv(labels_path, "A", "B")

    assert result["shared_records"] == 4
    assert result["cohens_kappa"] == 0.5
