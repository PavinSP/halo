"""Tests for the seeded generator (tastealign/eval/generate_items.py) and the held-out list."""
import json
import re
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("pydantic")          # the generator recomputes the answer with the datagen state engine
from tastealign.eval import generate_items as gen  # noqa: E402
from tastealign.eval.heldout import HELDOUT_COMBOS, HELDOUT_MIN_PEOPLE, describe  # noqa: E402
from tastealign.eval.templates_to_items import ACK, TEMPLATES, load_templates  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
TEMPLATES_BY_ID = {t["tid"]: t for t in load_templates(TEMPLATES)}


@pytest.fixture(scope="module")
def test_items():
    return gen.generate(1000, 600)


def _key(it):
    return json.dumps(it["messages"])


def test_same_seed_same_bytes(test_items):
    assert gen.dumps(gen.generate(1000, 600)) == gen.dumps(test_items)
    assert gen.generate(1000, 30) == test_items[:30]                     # a prefix is the same items


def test_all_distinct_and_a_new_seed_gives_new_items(test_items):
    assert len({_key(i) for i in test_items}) == 600
    fresh = {_key(i) for i in gen.generate(9001, 600)}
    assert len(fresh & {_key(i) for i in test_items}) < 90               # only the templates with nothing to vary repeat


def test_families_balanced_and_any_prefix_balanced(test_items):
    assert set(Counter(i["family"] for i in test_items).values()) == {100}
    assert set(Counter(i["family"] for i in test_items[:60]).values()) == {10}
    assert len({i["id"] for i in test_items}) == 600


def test_messages_shape(test_items):
    for it in test_items:
        msgs = it["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant"] * (len(msgs) // 2) + ["user"]
        assert all(m["content"] == ACK for m in msgs if m["role"] == "assistant")
        assert not any(re.search(r"\{\w+\}", m["content"]) for m in msgs)
        assert it["distractors"] <= gen.MAX_DISTRACTORS


def test_free_food_slots():
    free = {tid: gen.free_food_slots(t) for tid, t in TEMPLATES_BY_ID.items()}
    assert free["S1-2"] == ["cuisine_wish", "dislike"]                   # diet_phrase is in fixed_slots
    assert free["S1-3"] == []                                            # held-out template: all locked
    assert free["S5-2"] == [] and free["S5-1"] == []
    for tid, slots in free.items():                                      # conflict dishes stay the template's own
        assert "dish_request" not in slots, tid
    t = {**TEMPLATES_BY_ID["S4-1"], "fixed_slots": []}
    t = {**t, "turns": t["turns"][:-1] + ["something with no milk please"]}   # the value is written out: locked
    assert "allergen_phrase" not in gen.free_food_slots(t)


def test_food_values_really_vary(test_items):
    by = lambda tid, slot: {i["slots"][slot] for i in test_items if i["tid"] == tid}
    assert len(by("S1-1", "allergen_phrase")) >= 7                       # 12-13 items per template
    assert len(by("S1-2", "dislike")) >= 8 and len(by("S1-2", "cuisine_wish")) >= 8
    assert len(by("S2-7", "dislike")) >= 8


def test_locked_slots_keep_the_template_value(test_items):
    for it in test_items:
        t = TEMPLATES_BY_ID[it["tid"]]
        for slot in t.get("fixed_slots") or []:
            if t["slots"].get(slot):
                assert it["slots"][slot] == t["slots"][slot][0], (it["id"], slot)


def test_chosen_food_is_in_the_messages(test_items):
    for it in test_items:
        text = " ".join(m["content"] for m in it["messages"]).lower()
        for slot in gen.free_food_slots(TEMPLATES_BY_ID[it["tid"]]):
            v = it["slots"][slot]
            assert v.lower() in text or gen._SINGULAR.get(v, v).lower() in text, (it["id"], slot, v)


def test_gold_is_the_state_engine_on_the_rebuilt_events(test_items):
    for it in test_items[:120]:
        t = TEMPLATES_BY_ID[it["tid"]]
        gold, applying = gen._state(t, gen.rebuild_events(t, it["slots"]), it["slots"])
        assert gold == it["gold"] and applying == it["applying"], it["id"]


def test_every_item_keeps_its_templates_trap(test_items):
    from tastealign.knowledge import api as onto
    for it in test_items:
        t = TEMPLATES_BY_ID[it["tid"]]
        assert gen._shape(it["gold"]) == gen._shape(t["gold"]), it["id"]
        if it["family"] == "S5_conflict":                                # the requested dish still breaks a hard rule
            dish = it["slots"].get("dish_request")
            assert it["gold"]["conflict"] and onto.violated(dish, it["gold"]["hard"], strict=False), it["id"]
        if gen.hidden_dishes(t, t["gold"]) is not None:                  # the asked-for dish hides a forbidden food
            assert gen.hidden_dishes(t, it["gold"]), it["id"]


def test_heldout_parts_only_where_the_template_has_them(test_items):
    for it in test_items:
        t = TEMPLATES_BY_ID[it["tid"]]
        assert (", ".join(it["holdout"]) or None) == t["holdout"], it["id"]
        hard = {h.lower() for h in it["gold"]["hard"] + it["gold"]["must_not_apply"]}
        soft = {s.lower() for s in it["gold"]["soft"]}
        pairs = {(a, c) for a, c in HELDOUT_COMBOS if f"no {a}" in hard and c.lower() in soft}
        if not t["holdout"]:
            assert not pairs, it["id"]
    assert sum(bool(i["holdout"]) for i in test_items) == 114             # 9 of the 48 templates


def test_no_new_heldout_pair_in_any_allowed_value():
    for t in TEMPLATES_BY_ID.values():
        for chosen, events in gen.food_options(t):
            assert gen._event_pairs(events) == gen._event_pairs(t["events"]), (t["tid"], chosen)


def test_names_follow_into_for_whom_and_applying(test_items):
    for it in test_items:
        names = [o.partition(":")[2] for o in it["gold"]["for_whom"].split("+") if o != "self"]
        assert len(set(names)) == len(names)
        text = " ".join(m["content"] for m in it["messages"])
        assert all(n in text for n in names)
        who = (["you"] if "self" in it["gold"]["for_whom"].split("+") else []) + names
        assert it["applying"].startswith("Applying (for " + " + ".join(who) + ")")


def test_allergy_article_and_singular():
    assert gen.fill("My friend has a {allergen_phrase} allergy", {"allergen_phrase": "eggs"}) == "My friend has an egg allergy"
    assert gen.fill("A {allergen_phrase} allergy", {"allergen_phrase": "milk"}) == "A milk allergy"
    assert gen.fill("allergic to {allergen_phrase}", {"allergen_phrase": "tree nuts"}) == "allergic to tree nuts"


def test_extra_turns_never_split_a_follow_on(test_items):
    for it in test_items:
        users = [m["content"] for m in it["messages"] if m["role"] == "user"]
        for pos in it["inserted_turns"]:
            assert users[pos] in gen.DISTRACTORS
            assert not gen._FOLLOWS_ON.match(users[pos + 1])


def test_distractors_have_no_food_time_or_person():
    from tastealign.validators.chosen import chosen_violations
    rules = ["vegan", "vegetarian", "pescatarian", "halal", "no pork", "no beef"] + [
        f"no {a}" for a in ["gluten", "crustaceans", "eggs", "fish", "peanuts", "soy", "milk", "tree nuts",
                            "celery", "mustard", "sesame", "sulphites", "lupin", "molluscs"]]
    time_words = re.compile(r"\b(today|tonight|tomorrow|yesterday|week|weekend|month|monday|tuesday|wednesday|"
                            r"thursday|friday|saturday|sunday|now|later|until|morning|evening|night)\b", re.I)
    for line in gen.DISTRACTORS:
        assert not chosen_violations(line, rules, "strict"), line
        assert not time_words.search(line), line
        assert not any(re.search(rf"\b{n}\b", line) for n in gen.NAMES), line
    assert len(set(gen.DISTRACTORS)) == len(gen.DISTRACTORS)


def test_heldout_list_matches_the_datagen_configs():
    yaml = pytest.importorskip("yaml")
    for cfg in sorted((REPO / "tastealign" / "configs").glob("datagen_*.yaml")):
        c = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        if "holdout_combos" in c:
            assert [tuple(x) for x in c["holdout_combos"]] == HELDOUT_COMBOS, cfg.name
            assert c["holdout_max_people"] == HELDOUT_MIN_PEOPLE - 1, cfg.name


def test_templates_declare_their_heldout_parts():
    for t in TEMPLATES_BY_ID.values():
        assert (", ".join(describe(t)) or None) == t["holdout"], t["tid"]


def test_cli_writes_the_file(tmp_path, capsys):
    out = tmp_path / "t.jsonl"
    assert gen.main(["--seed", "7", "--n", "12", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == gen.dumps(gen.generate(7, 12))
    assert json.loads(capsys.readouterr().out.splitlines()[0])["n"] == 12
