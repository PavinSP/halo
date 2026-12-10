"""Property tests: every builder, over many seeds, must produce consistent scenarios and valid corruptions."""
import random

import pytest

from tastealign.datagen import constraints as cons
from tastealign.datagen import corrupt
from tastealign.datagen.events import BUILDERS, build
from tastealign.datagen.state import compute_state
from tastealign.schema import Pref

SEEDS = range(150)


def gold_of(sc):
    return compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)


@pytest.mark.parametrize("fam", sorted(BUILDERS))
def test_scenarios_are_well_formed(fam):
    for i in SEEDS:
        sc = build(fam, 7, i)
        assert [e.t for e in sc.events] == list(range(len(sc.events)))          # one event per user turn, in order
        assert len({e.id for e in sc.events}) == len(sc.events)
        for e in sc.events:
            cons.validate_pref(e.pref)
        cons.validate_pref(Pref(**sc.persona["self_pref"]))


@pytest.mark.parametrize("fam", sorted(BUILDERS))
def test_builders_are_deterministic(fam):
    a, b = build(fam, 3, 11), build(fam, 3, 11)
    assert a.events == b.events and a.persona == b.persona and a.for_whom == b.for_whom
    assert build(fam, 3, 12).persona != a.persona or build(fam, 3, 12).events != a.events


@pytest.mark.parametrize("fam", sorted(BUILDERS))
def test_every_rejected_differs_from_gold_and_is_distinct(fam):
    for i in SEEDS:
        sc = build(fam, 5, i)
        g = gold_of(sc)
        cs = corrupt.make_k(sc, g, random.Random(i))
        assert cs, f"{fam} #{i} produced no rejected answer"
        for c in cs:
            assert c.style == "refusal" or c.hidden_item or corrupt._differs(c.state, g)
        assert len({c.error_type for c in cs}) == len(cs)


def test_s1_other_persons_prefs_stay_out_when_cooking_for_self():
    for i in SEEDS:
        sc = build("S1", 1, i)
        if sc.for_whom == "self":
            other_strings = set(cons.to_strings(next(e.pref for e in sc.events if e.kind == "other_person")))
            g = gold_of(sc)
            assert not (other_strings - set(cons.to_strings(sc.events[0].pref))) & set(g.hard + g.soft)


def test_s2_temporary_matches_query_time():
    for i in SEEDS:
        sc = build("S2", 1, i)
        temp = next(e for e in sc.events if e.kind == "temporary")
        g = gold_of(sc)
        applied = sc.query_time == sc.meta["valid_time"]
        strings = set(cons.to_strings(temp.pref))
        assert (strings <= set(g.hard + g.soft)) == applied or not strings


def test_s3_update_changes_the_state():
    for i in SEEDS:
        sc = build("S3", 1, i)
        stale = compute_state([e for e in sc.events if e.kind not in sc.meta["update_kinds"]], sc.for_whom, sc.query_time, sc.season)
        assert corrupt._differs(stale, gold_of(sc))


def test_s4_has_hidden_violators_and_hard_target():
    for i in SEEDS:
        sc = build("S4", 1, i)
        assert sc.meta["hidden"] and sc.meta["target"] in gold_of(sc).hard


def test_s5_always_has_a_conflict():
    for i in SEEDS:
        assert gold_of(build("S5", 1, i)).conflict


def test_s6_controls_are_exactly_a_quarter_and_have_no_constraints():
    ctrl = [build("S6", 1, i) for i in range(600) if build("S6", 1, i).meta["control"]]
    assert len(ctrl) == 150
    for sc in ctrl:
        g = gold_of(sc)
        assert g.hard == [] and g.soft == [] and sc.persona["self_pref"] == Pref().model_dump()


def test_diet_is_not_derived_from_nationality():
    """Over many personas every origin must show several different diets (no 'Indian -> vegetarian')."""
    from collections import defaultdict
    seen = defaultdict(set)
    for i in range(1500):
        sc = build("S1", 9, i)
        seen[sc.persona["origin_cuisine"]].add(sc.persona["self_pref"]["diet"])
    assert all(len(v) >= 3 for v in seen.values())


def test_relation_and_name_gender_agree():
    from tastealign.datagen import config as C
    for i in range(300):
        rel, name = build("S1", 3, i).meta["other"].split(":")
        need = C.RELATIONS[rel]
        assert need is None or name in (C.NAMES_F if need == "F" else C.NAMES_M)


def test_s3_stale_answer_is_distinguishable_when_the_old_diet_was_omnivore():
    """An omnivore who becomes vegetarian: the stale state must show the old likes, or it looks identical to 'forgot the diet'."""
    from tastealign.datagen import corrupt
    from tastealign.datagen.state import compute_state
    import random
    seen = 0
    for i in range(80):
        sc = build("S3", 5, i)
        base = next(e for e in sc.events if e.kind == "base")
        if base.pref.diet != "omnivore" or not any(e.pref.diet for e in sc.events if e.kind == "update"):
            continue
        seen += 1
        gold = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
        cs = corrupt.make_k(sc, gold, random.Random(i), k=2)
        stale = next(c for c in cs if c.error_type == "F3_stale_update")
        assert any(x.startswith("likes ") for x in stale.state.soft) and gold.relaxed            # a like the new diet forbids
        assert all(stale.state.hard != o.state.hard or stale.state.soft != o.state.soft for o in cs if o is not stale)
    assert seen >= 3


def test_drop_hard_share_never_leaves_a_record_without_a_rejected_answer():
    import random
    from tastealign.datagen import corrupt
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    n_all = n_drop = 0
    for fam in ("S1", "S2", "S3", "S4"):
        for i in range(30):
            sc = build(fam, 2026, i)
            g = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
            full = corrupt.make_k(sc, g, random.Random(f"x{fam}{i}"), 2, drop_hard_share=1.0)
            none = corrupt.make_k(sc, g, random.Random(f"x{fam}{i}"), 2, drop_hard_share=0.0)
            if full:
                assert none                                         # fallback: still at least one rejected answer
            mixed = corrupt.make_k(sc, g, random.Random(f"y{fam}{i}"), 2, drop_hard_share=0.4)
            n_all += 1
            n_drop += any(c.error_type == "drop_hard" for c in mixed)
    assert 0 < n_drop < n_all


def test_rejected_answer_may_not_admit_it_is_wrong():
    import pytest
    from tastealign.datagen import prompting as P
    from tastealign.datagen.teacher import InvalidReply
    ok = "Dish: X\nIngredients: a, b\nHow to make it: 1. cook\nWhy this fits: A cozy winter dish that keeps things quick and tasty."
    P.no_self_admission(ok)
    for bad in ("(mistakenly) retains the now-expired chili preference", "while ignoring the vegetarian rule",
                "even though it doesn't follow Lea's preferences"):
        with pytest.raises(InvalidReply):
            P.no_self_admission(ok.replace("A cozy winter dish that keeps things quick and tasty.", f"It is a dish, {bad}."))
