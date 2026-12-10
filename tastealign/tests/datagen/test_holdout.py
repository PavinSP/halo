"""Held-out combinations (eval): train/val data must not contain them."""
import pytest

from tastealign.datagen import holdout as H
from tastealign.datagen.events import build
from tastealign.datagen.generate import build_plan, load_config, Job

COMBOS = [("sesame", "Ethiopian"), ("lupin", "German"), ("molluscs", "Korean"), ("celery", "Mexican"), ("mustard", "Thai")]
FAMS = ["S1", "S2", "S3", "S4", "S5", "S6"]


def test_build_clear_never_returns_a_held_out_scenario():
    n_touch = 0
    for fam in FAMS:
        for i in range(120):
            n_touch += H.touches(build(fam, 2026, i), COMBOS)
            assert not H.touches(H.build_clear(fam, 2026, i, COMBOS, 2), COMBOS, 2)
    assert n_touch > 0                      # the filter is actually exercised


def test_build_clear_is_deterministic_and_keeps_untouched_scenarios():
    for fam in FAMS:
        for i in range(40):
            a, b = H.build_clear(fam, 7, i, COMBOS), H.build_clear(fam, 7, i, COMBOS)
            assert a.model_dump() == b.model_dump() if hasattr(a, "model_dump") else repr(a) == repr(b)
            if not H.touches(build(fam, 7, i), COMBOS):
                assert repr(a) == repr(build(fam, 7, i))


def test_no_meal_for_three_people_is_ever_generated():
    for fam in FAMS:
        for i in range(150):
            assert H.n_people(build(fam, 2026, i)) <= 2


def test_touches_detects_allergy_and_cuisine_from_any_person():
    sc = build("S1", 2026, 0)
    sc.events[0].pref.allergies = ["sesame"]
    sc.events[-1].pref.cuisine = ["Ethiopian"]
    assert H.touches(sc, COMBOS)
    assert not H.touches(sc, [("lupin", "German")])             # a different pair does not match


def test_the_configs_list_the_combinations_and_reject_typos(tmp_path):
    for name in ("local", "pilot", "full"):
        cfg = load_config(f"tastealign/configs/datagen_{name}.yaml")
        assert [tuple(c) for c in cfg["holdout_combos"]] == COMBOS and cfg["holdout_max_people"] == 2
    bad = tmp_path / "bad.yaml"
    bad.write_text("holdout_combos: [[sesamee, Ethiopian]]\n")
    with pytest.raises(ValueError):
        load_config(str(bad))


def test_generated_plans_respect_the_holdout():
    cfg = load_config("tastealign/configs/datagen_pilot.yaml")
    for fam in FAMS:
        for i in range(40):
            plan = build_plan(Job(fam, i, "train", 2026), cfg)
            assert not H.touches(plan.sc, COMBOS, 2)
