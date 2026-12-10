import pytest
from pydantic import ValidationError

from tastealign.datagen import constraints as cons
from tastealign.datagen.state import compute_state
from tastealign.knowledge import api as onto
from tastealign.datagen.applying import SYSTEM_FORMAT, format_applying, parse_applying, who_label
from tastealign.schema import MasterRecord, Pref
from tests.datagen.helpers import E, evs


def make_record(**over):
    ev = evs(E(0, "base", diet="vegetarian", spice="spicy"))
    gold = compute_state(ev, "self", "next_week")
    base = dict(id="S1-000001", family="S1_ownership", split="train", seed=1, generator_version="0.1.0",
                persona={}, events=ev, query_time="next_week", gold_state=gold,
                messages=[{"role": "system", "content": SYSTEM_FORMAT},
                          {"role": "user", "content": "I'm vegetarian and love spicy food"},
                          {"role": "assistant", "content": "Noted!"},
                          {"role": "user", "content": "what should I cook next week?"}],
                chosen=format_applying(gold) + "\nDish: Chana masala")
    base.update(over)
    return MasterRecord(**base)


def test_valid_record_passes():
    assert make_record().gold_state.hard == ["vegetarian"]


def test_roles_must_alternate():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "a"}, {"role": "user", "content": "b"}]
    with pytest.raises(ValidationError):
        make_record(messages=msgs)


def test_last_turn_must_be_user():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    with pytest.raises(ValidationError):
        make_record(messages=msgs)


def test_chosen_must_start_with_applying_line():
    with pytest.raises(ValidationError):
        make_record(chosen="Dish: Chana masala")


def test_event_ids_must_be_unique():
    ev = evs(E(0, "base", diet="vegan"), E(1, "base", spice="mild"))
    ev[1].id = ev[0].id
    with pytest.raises(ValidationError):
        make_record(events=ev)


def test_vocab_rejects_unknown_words():
    with pytest.raises(ValueError):
        cons.validate_pref(Pref(diet="carnivore"))
    with pytest.raises(ValueError):
        cons.validate_pref(Pref(allergies=["strawberries"]))
    cons.validate_pref(Pref(diet="vegan", allergies=["tree nuts"]))


def test_applying_line_roundtrip():
    ev = evs(E(0, "base", diet="vegetarian", allergies=["peanuts"], cuisine=["South Indian"], spice="spicy"))
    line = format_applying(compute_state(ev, "self", "today", season="DE:12"))
    assert line == "Applying (for you): vegetarian; no peanuts; South Indian; spicy; seasonal"
    assert parse_applying(line) == ("you", ["vegetarian", "no peanuts", "South Indian", "spicy", "seasonal"])
    assert parse_applying("no format here") is None


def test_who_label():
    assert who_label("self") == "you" and who_label("friend:Arjun") == "Arjun"
    assert who_label("self+friend:Arjun") == "you + Arjun"


def test_ontology_hidden_and_expand():
    assert "ghee" in onto.expand(["no milk"]) and "ghee" in onto.hidden_violators(["vegan"], strict=False)
    assert "egg dosa" not in onto.expand(["vegan"])                 # dishes are not ingredients
    assert onto.violated("tahini", ["no sesame", "vegan"]) == ["no sesame"]


def test_ontology_scan_handles_false_friends_and_hidden_items():
    assert onto.text_violates("tofu, coconut milk, soy sauce, oil", ["vegan", "no milk"]) == []
    assert onto.text_violates("tofu, oyster sauce, garlic", ["vegan"]) == ["vegan"]
    assert onto.text_violates("peanut butter, bread", ["no peanuts", "no milk"], strict=False) == ["no peanuts"]   # bread is only "milk?" in the CSV
    assert onto.text_violates("peanut butter, bread", ["no milk"]) == ["no milk"]                                  # strict: unsure counts
    assert onto.text_violates("vegan oyster sauce, broccoli", ["vegan"]) == []
    assert onto.text_violates("butternut squash, eggplant, butter beans", ["vegan"]) == []
    assert onto.text_violates("ghee, rice", ["no milk"]) == ["no milk"]


def test_constraint_strings_come_from_the_contract_vocab():
    """The generator must speak the exact strings of tastealign/vocab.py (owner: knowledge owner)."""
    from tastealign import vocab
    g = compute_state(evs(E(0, "base", diet="vegan", allergies=["peanuts"], dislikes=["mushrooms"], cuisine=["Thai"],
                            spice="medium", max_time_min=30, budget_eur=8.0, likes=["tofu"], soft=["low oil"])),
                      "self", "today", season="DE:12")
    assert g.hard == ["vegan", "no peanuts", "no mushrooms"]
    assert g.soft == ["Thai", "medium", "max 30 min", "budget €8", "likes tofu", "low oil", "seasonal:DE:12"]
    assert all(vocab.canonicalize(c) is not None for c in g.hard + g.soft)


def test_training_system_message_is_the_eval_contract_text_and_format_only():
    from tastealign import response_format as RF
    from tastealign.datagen import applying
    assert applying.SYSTEM_FORMAT is RF.SYSTEM_FORMAT                     # one text for training and eval
    for rule in ("Never invent", "expired temporary", "other people's preferences"):
        assert rule not in RF.SYSTEM_FORMAT                               # the rules are learned from data, not told in the prompt
