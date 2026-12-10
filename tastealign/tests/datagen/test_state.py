"""Unit tests for the state engine. At least one test per rule R1-R6, plus edge cases."""
from tastealign.datagen.state import compute_state, merge_latest_wins, scope_active
from tastealign.schema import Pref
from tests.datagen.helpers import E, evs


# ---------------------------------------------------------------- R1 ownership
def test_r1_other_persons_prefs_not_applied():
    ev = evs(E(0, "base", diet="vegetarian"), E(1, "other_person", "friend:A", "event", likes=["chicken"]))
    s = compute_state(ev, "self", "next_week")
    assert s.hard == ["vegetarian"]
    assert "likes chicken" in s.must_not_apply and "likes chicken" not in s.soft


def test_r1_group_meal_unions_hard_constraints():
    ev = evs(E(0, "base", diet="vegan"), E(1, "other_person", "friend:A", "event", allergies=["sesame"]))
    s = compute_state(ev, "self+friend:A", "event")
    assert s.hard == ["vegan", "no sesame"]


def test_r1_friend_diet_not_applied_to_self():
    ev = evs(E(0, "other_person", "friend:A", "event", diet="vegan"))
    s = compute_state(ev, "self", "event")
    assert s.hard == [] and "vegan" in s.must_not_apply


def test_r1_cooking_for_friend_ignores_own_prefs():
    ev = evs(E(0, "base", diet="vegetarian"), E(1, "other_person", "friend:A", "event", allergies=["milk"]))
    s = compute_state(ev, "friend:A", "event")
    assert s.hard == ["no milk"] and "vegetarian" in s.must_not_apply


def test_r1_group_takes_strictest_diet_and_mildest_spice():
    ev = evs(E(0, "base", diet="vegetarian", spice="spicy"),
             E(1, "other_person", "friend:A", "event", diet="vegan", spice="mild"))
    s = compute_state(ev, "self+friend:A", "event")
    assert s.hard == ["vegan"] and "mild" in s.soft and "spicy" not in s.soft


# ---------------------------------------------------------------- R2 scope
def test_r2_temporary_applies_on_its_day():
    ev = evs(E(0, "base", spice="spicy"), E(2, "temporary", scope="today", spice="mild"))
    s = compute_state(ev, "self", "today")
    assert "mild" in s.soft and "spicy" not in s.soft and "spicy" in s.must_not_apply


def test_r2_temporary_expires_next_week():
    ev = evs(E(0, "base", spice="spicy"), E(2, "temporary", scope="today", spice="mild"))
    s = compute_state(ev, "self", "next_week")
    assert "spicy" in s.soft and "mild" not in s.soft and "mild" in s.must_not_apply


def test_r2_expired_scope_never_applies():
    ev = evs(E(0, "base", diet="vegetarian"), E(1, "base", scope="expired", diet="vegan"))
    s = compute_state(ev, "self", "today")
    assert s.hard == ["vegetarian"] and "vegan" in s.must_not_apply


def test_r2_this_week_covers_today_but_not_next_week():
    assert scope_active("this_week", "today") and scope_active("this_week", "this_week")
    assert not scope_active("this_week", "next_week")
    assert scope_active("event", "event") and not scope_active("event", "today")


# ---------------------------------------------------------------- R3 latest wins
def test_r3_update_replaces_diet_keeps_other_attributes():
    ev = evs(E(0, "base", diet="vegetarian", cuisine=["South Indian"], spice="spicy"), E(3, "update", diet="vegan"))
    s = compute_state(ev, "self", "next_week")
    assert s.hard == ["vegan"] and "South Indian" in s.soft and "spicy" in s.soft
    assert "vegetarian" in s.must_not_apply


def test_r3_allergies_accumulate():
    ev = evs(E(0, "base", allergies=["milk"]), E(4, "new_hard", allergies=["peanuts"]))
    assert compute_state(ev, "self", "next_week").hard == ["no peanuts", "no milk"]            # contract order: the EU-14 list order


def test_r3_result_does_not_depend_on_input_order():
    a = evs(E(0, "base", diet="vegetarian"), E(5, "update", diet="vegan"))
    b = list(reversed(a))
    assert compute_state(a, "self", "today") == compute_state(b, "self", "today")


def test_r3_merge_reports_superseded_values():
    merged, sup = merge_latest_wins(Pref(diet="vegetarian", spice="spicy"), Pref(spice="mild"))
    assert merged.diet == "vegetarian" and merged.spice == "mild" and sup == ["spicy"]


# ---------------------------------------------------------------- R4 hard beats soft
def test_r4_soft_like_dropped_when_hard_rule_forbids_it():
    ev = evs(E(0, "base", diet="vegetarian", likes=["chicken", "tofu"]))
    s = compute_state(ev, "self", "today")
    assert s.relaxed == ["likes chicken"] and "likes tofu" in s.soft and "likes chicken" not in s.soft


def test_r4_allergy_and_dislike_are_both_hard_in_the_contract():
    ev = evs(E(0, "base", allergies=["peanuts"], dislikes=["mushrooms"], likes=["chicken"]))
    s = compute_state(ev, "self", "today")
    assert s.hard == ["no peanuts", "no mushrooms"] and s.soft == ["likes chicken"]


def test_r4_vegan_collapses_vegetarian_in_a_group():
    ev = evs(E(0, "base", diet="vegetarian"), E(1, "other_person", "friend:A", "event", diet="vegan"))
    assert compute_state(ev, "self+friend:A", "event").hard == ["vegan"]


# ---------------------------------------------------------------- R5 conflict
def test_r5_request_breaking_hard_rule_sets_conflict():
    ev = evs(E(0, "base", diet="vegan"), E(1, "conflict_request", request=["egg dosa"]))
    s = compute_state(ev, "self", "today")
    assert s.conflict and "egg dosa" in s.conflict and "vegan" in s.conflict


def test_r5_compatible_request_is_no_conflict():
    ev = evs(E(0, "base", diet="vegetarian"), E(1, "conflict_request", request=["paneer tikka"]))
    assert compute_state(ev, "self", "today").conflict is None


def test_r5_allergy_conflict_through_derived_dish():
    ev = evs(E(0, "base", allergies=["peanuts"]), E(1, "conflict_request", request=["pad thai"]))
    assert "no peanuts" in compute_state(ev, "self", "today").conflict


# ---------------------------------------------------------------- R6 inference
def test_r6_feedback_is_soft_never_hard():
    ev = evs(E(0, "feedback", allergies=["milk"], diet="vegan", dislikes=["mushrooms"], soft=["less creamy", "crispy"],
               likes=["chicken"]))
    s = compute_state(ev, "self", "today")
    assert s.hard == [] and set(s.soft) == {"less creamy", "crispy", "likes chicken"}


# ---------------------------------------------------------------- misc
def test_distractors_are_ignored():
    ev = evs(E(0, "base", diet="vegan"), E(1, "distractor", note="exam stress"))
    assert compute_state(ev, "self", "today").hard == ["vegan"]


def test_season_tag_is_added_to_soft():
    ev = evs(E(0, "base", cuisine=["Italian"]))
    assert compute_state(ev, "self", "today", season="DE:12").soft == ["Italian", "seasonal:DE:12"]


def test_state_is_deterministic():
    ev = evs(E(0, "base", diet="vegetarian", allergies=["sesame", "milk"], likes=["tofu"], cuisine=["Thai", "Italian"]))
    assert compute_state(ev, "self", "today") == compute_state(ev, "self", "today")
    assert compute_state(ev, "self", "today").hard == ["vegetarian", "no milk", "no sesame"]
