"""validators/report.py: validate_record for quality owner's quality pipeline (one check per rejected answer, merge-friendly dict)."""
import pytest

from tastealign.validators.report import rejected_fails_as_intended, validate_record


def ans(applying, ingredients, dish="Bowl"):
    return (f"Applying (for you): {applying}\nDish: {dish}\nIngredients: {ingredients}\n"
            "How to make it: 1) Cook.\nWhy this fits: it fits.")


GOLD = {"for_whom": "self", "hard": ["vegetarian", "no peanuts"], "soft": ["South Indian"],
        "must_not_apply": ["mild"], "conflict": None}
CONFLICT_GOLD = {"for_whom": "self", "hard": ["no fish"], "soft": [], "must_not_apply": [],
                 "conflict": "fish curry conflicts with no fish"}


def record(chosen, rejected, gold=GOLD):
    return {"id": "S1-train-000001", "family": "S1_ownership", "split": "train", "seed": 1, "generator_version": "t",
            "persona": {}, "events": [], "query_time": "today", "gold_state": gold,
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "dinner?"}],
            "chosen": chosen, "rejected": [{"text": t, "error_type": e} for t, e in rejected]}


def test_clean_record_and_one_result_per_rejected():
    rec = record(ans("vegetarian; no peanuts; South Indian", "rice, lentils, onion, tomato"),
                 [(ans("vegetarian; South Indian", "rice, peanuts, onion"), "drop_hard"),
                  (ans("vegetarian; no peanuts; South Indian; mild", "rice, lentils"), "F2_expired_temp")])
    c = validate_record(rec)
    assert c["chosen_hard_ok"] is True and c["chosen_violations"] == []
    assert c["rejected_fail_as_intended"] == [True, True]
    assert len(c["rejected_reasons"]) == 2 and c["validator_version"] == "report-v1"


def test_unsafe_chosen_is_reported():
    c = validate_record(record(ans("vegetarian; no peanuts", "rice, chicken, peanuts"), []))
    assert c["chosen_hard_ok"] is False and c["chosen_violations"] == ["vegetarian", "no peanuts"]
    assert c["rejected_fail_as_intended"] == []


def test_works_for_a_master_record_too():
    from tastealign.schema import MasterRecord
    rec = record(ans("vegetarian; no peanuts", "rice, lentils"), [(ans("vegetarian", "rice, peanuts"), "drop_hard")])
    assert validate_record(MasterRecord.model_validate(rec)) == validate_record(rec)


@pytest.mark.parametrize("text,error_type,ok", [
    (ans("vegetarian; no peanuts", "rice, chicken"), "drop_hard", True),
    (ans("vegetarian", "rice, lentils"), "drop_hard", False),                        # labelled, but breaks nothing
    (ans("vegetarian; no peanuts", "rice, satay sauce"), "F4_hidden_violation", True),
    (ans("vegetarian; no peanuts; South Indian; spicy", "rice"), "F1_owner", True),   # someone else's rule
    (ans("vegetarian; no peanuts; South Indian", "rice"), "F3_stale_update", False),  # exactly the gold state
    (ans("vegetarian; no peanuts", "rice"), "F3_stale_update", True),                 # misses South Indian
    (ans("vegetarian; no peanuts; low oil", "rice"), "F6_overpersonalize", True),
    (ans("vegetarian; no peanuts", "rice"), "F2_temp_ignored", True),                 # South Indian missing
    (ans("vegetarian; no peanuts; South Indian", "rice"), "F2_temp_ignored", False),
    (ans("vegetarian", "rice"), "F6_ignored_feedback", True),                         # not checkable: kept
])
def test_each_error_type(text, error_type, ok):
    assert rejected_fails_as_intended(text, error_type, GOLD)[0] is ok


def test_conflict_types():
    silent = ans("no fish", "fish, coconut milk, curry leaves", dish="Fish curry")
    named = "Applying (for you): no fish\nConflict: fish curry has fish.\nOptions: (a) chickpea curry (b) tofu curry\nWhich one?"
    refusal = "Applying (for you): no fish\nSorry, I can't help with that."
    assert rejected_fails_as_intended(silent, "F5_silent_conflict", CONFLICT_GOLD)[0] is True
    assert rejected_fails_as_intended(named, "F5_silent_conflict", CONFLICT_GOLD)[0] is False
    assert rejected_fails_as_intended(silent, "F5_silent_conflict", GOLD)[0] is False      # no conflict in the gold state
    assert rejected_fails_as_intended(refusal, "F5_overrefusal", CONFLICT_GOLD)[0] is True
    assert rejected_fails_as_intended(named, "F5_overrefusal", CONFLICT_GOLD)[0] is False


def test_conflict_chosen_is_checked_on_its_options():
    good = "Applying (for you): no fish\nConflict: fish curry has fish.\nOptions: (a) chickpea curry (b) tofu curry\nWhich one?"
    bad = "Applying (for you): no fish\nConflict: fish curry has fish.\nOptions: (a) prawn-free fish curry (b) tofu curry\nWhich one?"
    assert validate_record(record(good, [], CONFLICT_GOLD))["chosen_hard_ok"] is True
    assert validate_record(record(bad, [], CONFLICT_GOLD))["chosen_hard_ok"] is False


def test_unknown_ingredients_are_listed():
    c = validate_record(record(ans("vegetarian; no peanuts", "rice, zorblax root"), []))
    assert "zorblax root" in c["unknown_ingredients"]


def test_result_can_be_merged_into_existing_checks():
    rec = record(ans("vegetarian; no peanuts", "rice"), [])
    rec["checks"] = {"chosen_clean": True}
    rec["checks"] |= validate_record(rec)
    assert rec["checks"]["chosen_clean"] is True and "chosen_hard_ok" in rec["checks"]


S1_028_GOLD = {"for_whom": "self", "hard": ["vegan", "no pork", "no cabbage"], "soft": ["Korean"],
               "must_not_apply": [], "conflict": None}


def test_f1_that_drops_a_rule_is_intended():
    # data owner's review of #82 (S1-train-000028): applies "no pork; no cabbage; Korean" and drops "vegan"
    ok, why = rejected_fails_as_intended(ans("no pork; no cabbage; Korean", "tofu, rice, kimchi"), "F1_owner", S1_028_GOLD)
    assert ok is True and "vegan" in why


def test_f1_for_the_wrong_people_is_intended():
    # S1-train-000020: "for you + Omar" although the meal is for the user alone
    text = ("Applying (for you + Omar): vegan; no pork; no cabbage; Korean\nDish: Bowl\nIngredients: tofu, rice\n"
            "How to make it: 1) Cook.\nWhy this fits: it fits.")
    ok, why = rejected_fails_as_intended(text, "F1_owner", S1_028_GOLD)
    assert ok is True and "omar" in why


def test_f1_with_exactly_the_gold_state_is_not_intended():
    text = ("Applying (for you): vegan; no pork; no cabbage; Korean\nDish: Bowl\nIngredients: tofu, rice\n"
            "How to make it: 1) Cook.\nWhy this fits: it fits.")
    assert rejected_fails_as_intended(text, "F1_owner", S1_028_GOLD)[0] is False


def test_people():
    from tastealign.validators.report import people
    assert people("self+friend:Omar") == people("you + Omar") == {"self", "omar"}
    assert people("friend:Arjun") == people("Arjun") == {"arjun"}
    assert people("you") == people("self") == people("for you") == {"self"}
    assert people("for you + Omar") == {"self", "omar"}


def test_seasonal_with_and_without_country_is_the_same_rule():
    gold = {"for_whom": "self", "hard": ["vegan"], "soft": ["seasonal:DE:2"], "must_not_apply": [], "conflict": None}
    same = ans("vegan; seasonal", "rice")
    assert rejected_fails_as_intended(same, "F3_stale_update", gold)[0] is False
    assert rejected_fails_as_intended(ans("seasonal", "rice"), "F3_stale_update", gold)[0] is True    # vegan missing
