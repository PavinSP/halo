import json

from tastealign.datagen.overlap import TemplateIndex, find_overlaps, main, words

TEMPLATE = ["my cat knocked my coffee onto the laptop this morning, it somehow survived",
            "{friend_name} is coming for dinner on saturday and would like it pescatarian",
            "so very annoying!"]


def idx():
    return TemplateIndex(TEMPLATE)


def rec(rid, *users):
    msgs = [{"role": "system", "content": "s"}]
    for u in users:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": "Got it."}]
    return {"id": rid, "messages": msgs[:-1]}


def test_words_ignores_case_and_punctuation():
    assert words("It's SO, annoying!") == ["it's", "so", "annoying"]


def test_copy_with_other_punctuation_is_caught():
    m = idx().match("My cat knocked my coffee onto the laptop this morning!!")
    assert m and "cat knocked" in m


def test_shared_run_of_seven_words_is_caught():
    assert idx().match("ha, my cat knocked my coffee onto the floor") is not None


def test_shorter_shared_run_inside_a_long_message_is_fine():
    assert idx().match("hey, my cat knocked my coffee over again and i was furious about it") is None


def test_short_message_copied_out_of_a_template_message_is_caught():
    assert idx().match("the laptop this morning, it somehow survived") is not None
    assert idx().match("the laptop this") is None                              # under 4 words


def test_ngrams_do_not_run_across_a_slot():
    assert idx().match("lea is coming for dinner on saturday and would like it vegan") is not None   # 7 words after the slot
    assert idx().match("is coming for dinner on friday and would like it vegan") is None             # 6 words, then differs
    assert idx().match("lea would like it pescatarian for dinner") is None


def test_short_template_matches_only_as_a_whole_message():
    assert idx().match("So very annoying") is not None
    assert idx().match("the train was so very annoying today") is None


def test_find_overlaps_lists_records_and_template():
    r = find_overlaps([rec("S1-1", "hi", "my cat knocked my coffee onto the laptop"), rec("S1-2", "hello", "i am vegan")], idx())
    assert list(r) == ["S1-1"] and "cat knocked" in r["S1-1"][0][1]


def test_cli_drops_overlapping_records(tmp_path):
    t, d, o = tmp_path / "t", tmp_path / "d", tmp_path / "o"
    t.mkdir(), d.mkdir()
    (t / "S1.jsonl").write_text(json.dumps({"turns": TEMPLATE}) + "\n")
    (d / "master_train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
        rec("S1-train-1", "my cat knocked my coffee onto the laptop"), rec("S2-train-2", "i am vegan")]))
    assert main(["--templates", str(t), "--data", str(d), "--out", str(o)]) == 1
    kept = [json.loads(l)["id"] for l in (o / "master_train.jsonl").read_text().splitlines()]
    assert kept == ["S2-train-2"]
    assert main(["--templates", str(t), "--data", str(o)]) == 0
