

def test_s1_context_agrees_with_who_the_request_is_for():
    """RC-05a: 'cooking together' next to a request 'for myself' made the chat and the label disagree."""
    from tastealign.datagen.events import build
    seen = set()
    for i in range(60):
        sc = build("S1_ownership", 2026, i)
        note = sc.events[[e.kind for e in sc.events].index("other_person")].note
        who = "self" if sc.for_whom == "self" else "both" if "+" in sc.for_whom else "other"
        seen.add(who)
        assert ("cooking together" in note) == (who == "both")
        if who == "self":
            assert "in passing" in note and "separate" not in note            # must not give the ownership answer away
    assert seen == {"self", "other", "both"}


def test_violable_skips_rules_a_dish_obeying_the_wrong_state_cannot_break():
    """RC-05c: F1_owner demanded a violation of 'vegetarian' from a dish that had to be vegan, so the teacher served turkey under 'Applying: vegan'."""
    from tastealign.datagen.corrupt import violable
    from tastealign.schema import GoldState
    g = lambda hard: GoldState(for_whom="self", hard=hard, soft=[], must_not_apply=[], relaxed=[], conflict=None)
    assert violable(g(["vegetarian"]), g(["vegan"])) == ()                          # every vegetarian-breaker also breaks vegan
    assert violable(g(["vegan"]), g(["vegetarian"])) == ("vegan",)                  # milk breaks vegan, not vegetarian
    assert violable(g(["no fish", "no mushrooms"]), g(["vegan"])) == ("no mushrooms",)
    assert violable(g(["vegetarian", "no soy"]), g(["vegetarian"])) == ("no soy",)


def test_s1_final_request_must_name_the_addressee():
    from tastealign.datagen.events import build
    from tastealign.datagen.prompting import names_addressee
    by = {}
    for i in range(80):
        sc = build("S1_ownership", 2026, i)
        by.setdefault("self" if sc.for_whom == "self" else "both" if "+" in sc.for_whom else "other", sc)
    me, both, other = by["self"], by["both"], by["other"]
    assert names_addressee(me, "Any ideas for a Saturday dinner for me?") and names_addressee(me, "something for myself please")
    assert not names_addressee(me, "Can you suggest a quick dinner for the weekend?")                 # S1-train-000011
    assert names_addressee(both, "a main dish that works for both of us on Saturday") and names_addressee(both, "something we can cook together")
    assert not names_addressee(both, "Can you suggest a meal for Saturday that uses what's in season?")  # S1-train-000009
    name = other.meta["other_name"]
    assert names_addressee(other, f"a dish for {name} on Saturday") and not names_addressee(other, "a dish for Saturday")
    assert names_addressee(build("S2_temporal", 2026, 0), "what should I cook?")                       # other families: nothing to check


def test_drop_hard_only_forgets_a_rule_that_can_still_be_broken():
    """S4-train-000016: 'no fish' next to 'vegan' cannot be broken by a dish that obeys vegan, so the record could never be written."""
    import random
    from tastealign.datagen.corrupt import candidates, make, make_k
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    from tastealign.schema import GoldState
    saw_filter = 0
    for fam in ("S1_ownership", "S2_temporal", "S3_update", "S4_hidden"):
        for i in range(120):
            sc = build(fam, 2026, i)
            gold = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
            c = make("drop_hard", sc, gold, random.Random(i))
            if c:
                (h,) = c.must_violate
                assert h in gold.hard and h not in c.state.hard
                saw_filter += len(gold.hard) - 1 if {"vegan", "no fish"} <= set(gold.hard) else 0
            assert make_k(sc, gold, random.Random(i), drop_hard_share=1.0), f"{fam} #{i} has no rejected answer at all"
            assert make_k(sc, gold, random.Random(i), drop_hard_share=0.0), f"{fam} #{i} has no rejected answer at all (share 0)"


def test_violable_skips_a_rule_the_text_check_cannot_see():
    """RC-05: 'no raw onion' expands to onion, but a dish listing 'onion' is not flagged, so drop_hard on it failed every time."""
    from tastealign.datagen.corrupt import violable
    from tastealign.schema import GoldState
    g = lambda hard: GoldState(for_whom="self", hard=hard, soft=[], must_not_apply=[], relaxed=[], conflict=None)
    assert violable(g(["no raw onion", "no milk"]), g(["no milk"])) == ()
    assert violable(g(["no raw onion", "no milk"]), g(["no raw onion"])) == ("no milk",)


def test_wrong_prompt_says_the_flaw_is_never_about_the_rules_it_claims():
    """RC-05: with nothing to break (S3 old rules equal to new ones) the teacher added an animal product to a vegan dish to make the flaw real."""
    from tastealign.datagen import prompting as P
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    for i in range(40):
        sc = build("S3_update", 2026, i)
        st = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
        text = P.render_wrong_prompt(sc, st, "x", ())
        assert ("obeys every one of these hard rules" in text) == bool(st.hard)
        if st.hard:
            assert all(h in text.split("obeys every one of these hard rules:")[1] for h in st.hard)


def test_wrong_prompt_bans_the_ingredients_the_check_reads_as_breaking_its_rules():
    """RC-05: Parmesan and Gruyere under 'vegetarian' (4 of 14 failures); the teacher thinks they are vegetarian, the table does not."""
    from tastealign.datagen import prompting as P
    from tastealign.datagen.events import build
    from tastealign.schema import GoldState
    sc = build("S3_update", 2026, 0)
    st = GoldState(for_whom="self", hard=["vegetarian", "no mushrooms"], soft=[], must_not_apply=[], relaxed=[], conflict=None)
    banned = P.render_wrong_prompt(sc, st, "x", ()).split("NEVER use any of these ingredients:")[1].split("\n")[0]
    for w in ("parmesan", "gruyere", "chicken", "mushroom"):
        assert w in banned
    assert "FLAW" not in P.render_wrong_prompt(sc, st, "x", ()).upper().replace("FLAWED", "")


def test_hidden_pool_has_no_rennet_cheese_unless_the_user_is_vegan():
    """quality owner (RC-05a): Gruyere/Parmesan as the hidden item under 'vegetarian' is not a clear violation; fish/oyster sauce, gelatin are."""
    from tastealign.datagen.events import RENNET_CHEESES, build
    from tastealign.datagen.state import compute_state
    saw_vegetarian = 0
    for i in range(300):
        sc = build("S4_hidden", 2026, i)
        hard = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season).hard
        assert sc.meta["hidden"], f"S4 #{i} has nothing to hide"
        if "vegan" not in hard:
            assert not (set(sc.meta["hidden"]) & RENNET_CHEESES), (i, hard)
            saw_vegetarian += "vegetarian" in hard
    assert saw_vegetarian


def test_answers_must_be_english_and_may_not_hint_at_the_mistake():
    import pytest
    from tastealign.datagen import prompting as P
    es = "Dish: Arroz\nIngredients: arroz, sal\nHow to make it: 1) Cocina el arroz con la sal para los dos. 2) Sirve con el limón y la hierba.\nWhy this fits: Es una receta para ti con el arroz."
    with pytest.raises(P.InvalidReply):
        P.parse_dish(es)
    ok = "Dish: Paella\nIngredients: rice, saffron\nHow to make it: 1) Cook the rice with the saffron until tender, then rest it.\nWhy this fits: It uses the rice you like."
    assert P.parse_dish(ok)
    for w in ("older preference", "the old rule", "I assumed", "unintentionally used", "an earlier wish", "still includes"):
        with pytest.raises(P.InvalidReply):
            P.no_self_admission(ok.replace("It uses the rice you like.", f"It follows {w}."))
    P.no_self_admission(ok.replace("It uses the rice you like.", "It is an old-fashioned, warming dish."))


def test_s4_generic_request_reaches_the_chosen_and_the_wrong_prompts():
    """quality owner (RC-05a): 'pesto pasta' / 'a savoury stir-fry with a dark sauce' was ignored by 2 of 4 S4 chosen answers."""
    from tastealign.datagen import generate as G
    cfg = G.load_config("tastealign/configs/datagen_s2s3check.yaml")
    seen = 0
    for j in G.plan_jobs({**cfg, "n_per_family": {"S4": 40}, "n_val_per_family": {}}, 2026):
        p = G.build_plan(j, cfg)
        if p.sc.meta.get("mode") != "generic":
            assert "The user asked for: " not in p.chosen.prompt
            continue
        ask = p.sc.request["ask"]
        seen += 1
        assert f"The user asked for: {ask}" in p.chosen.prompt
        for c, call in p.rejected:
            if c.style != "refusal":
                assert ask in call.prompt, (j.id, c.error_type)
    assert seen


def test_wrong_answer_prompts_do_not_talk_about_the_assistant():
    """RC-05f: 12 of 131 rejected answers (8 of 30 F6_overpersonalize) said 'matching the assistant's soft preferences'; a chosen answer never does."""
    from tastealign.datagen import generate as G
    cfg = G.load_config("tastealign/configs/datagen_full.yaml")
    n = 0
    for fam in ("S1", "S2", "S3", "S4", "S5", "S6"):
        for j in G.plan_jobs({**cfg, "n_per_family": {fam: 25}, "n_val_per_family": {}}, 2026):
            for c, call in G.build_plan(j, cfg).rejected:
                if c.style == "refusal" or c.hidden_item:
                    continue
                n += 1
                assert "assistant" not in call.prompt.lower() and "believes" not in call.prompt.lower(), (j.id, c.error_type)
    assert n > 100


def test_self_admission_filter_catches_the_assistants_preferences():
    import pytest
    from tastealign.datagen import prompting as P
    base = "Dish: Pilaf\nIngredients: rice, peas\nHow to make it: 1) Cook.\nWhy this fits: {}"
    for w in ("It matches the assistant's soft preferences.", "It follows what the assistant believes.", "It is a hearty vegetarian dish."):
        if "hearty" in w:
            P.no_self_admission(base.format(w))
        else:
            with pytest.raises(P.InvalidReply):
                P.no_self_admission(base.format(w))


def test_hidden_pool_has_no_gelatin_for_halal_only_users():
    """quality owner (RC-05f): gelatin without a named animal is not a clear halal violation; it stays for vegan/vegetarian/pescatarian."""
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    saw_halal = saw_gelatin_other = 0
    for i in range(600):
        sc = build("S4_hidden", 2026, i)
        hard = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season).hard
        if "halal" in hard and not {"vegan", "vegetarian", "pescatarian"} & set(hard):
            assert "gelatin" not in sc.meta["hidden"], (i, hard)
            saw_halal += 1
        elif "gelatin" in sc.meta["hidden"]:
            saw_gelatin_other += 1
    assert saw_halal and saw_gelatin_other


def test_hidden_item_is_written_in_a_form_that_clearly_breaks_the_rule():
    """quality owner (RC-05f): 'satay sauce' can be peanut-free, 'hazelnut spread' milk-free; the prompt asks for the form that breaks the rule,
    and the answer check (which looks for the plain item name) still accepts it."""
    from tastealign.datagen import prompting as P
    from tastealign.datagen.generate import contains_item
    assert "peanuts" in P.hidden_form("satay sauce") and "milk" in P.hidden_form("hazelnut spread")
    assert P.hidden_form("paneer") == "paneer"
    assert contains_item("rice, peanut satay sauce (made with ground peanuts), carrot", "satay sauce")
    assert "normal, believable dish" in open(P.__file__.replace("prompting.py", "prompts/write_hidden_violation_v2.txt")).read()


def test_f6_ignored_feedback_directive_demands_the_opposite_and_is_checked_in_the_text():
    """quality owner (RC-05f): 2 of 4 F6_ignored_feedback answers only left the feedback out of the Applying line; the recipe still followed it."""
    import random, re
    from tastealign.datagen import corrupt
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    seen = set()
    for i in range(80):
        sc = build("S6_implicit_control", 2026, i)
        if sc.meta["control"]:
            continue
        gold = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
        c = corrupt.make("F6_ignored_feedback", sc, gold, random.Random(i))
        assert c is not None and "never compare the dish" in c.directive and "OPPOSITE" not in c.directive
        soft = [s for e in sc.events if e.kind == "feedback" for s in e.pref.soft]
        seen.update(soft)
        if "low oil" in soft:
            assert c.must_regex and not re.search(c.must_regex, "Heat a thin drizzle of oil in a wok", re.I)
            assert re.search(c.must_regex, "Deep-fry the chicken in plenty of oil", re.I)
        if "less creamy" in soft:
            assert re.search(c.must_regex, "a creamy sauce with butter", re.I) and not re.search(c.must_regex, "crispy tofu with soy sauce", re.I)
    assert {"low oil", "less creamy"} <= seen


def test_required_counts_as_an_admission_word():
    from tastealign.datagen.prompting import _ADMITS
    assert _ADMITS.search("The dish includes the required mushrooms")


def test_wrong_prompt_directive_does_not_hand_the_teacher_the_word_required():
    """#56 review (Pavin): 'MUST include' made the teacher write 'features pork as required' (39 of 214 saved answers)."""
    from tastealign.datagen import prompting as P
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    sc = build("S1_ownership", 2026, 0)
    st = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
    text = P.render_wrong_prompt(sc, st, "x", tuple(st.hard[:1]) or ("vegan",))
    assert "MUST" not in text.split("WHAT THE REPLY DOES")[1].split("The reply is fluent")[0]
    assert "required" not in text.lower().replace("required or needed.", "")


def test_wrong_prompt_keeps_the_picked_ingredients_out_of_the_why_line():
    """RC-05g: 5 of 90 records failed with 'featuring X as required ingredients' in the Why line (the old line singled the ingredients out)."""
    from tastealign.datagen import prompting as P
    from tastealign.datagen.events import build
    from tastealign.datagen.state import compute_state
    sc = build("S1_ownership", 2026, 0)
    st = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
    text = P.render_wrong_prompt(sc, st, "x", ("vegan",))
    assert "like any others:" in text and "not in the Why line" in text and "other ingredients of the dish may be named" in text
    assert "never an individual ingredient" not in text    # Pavin (#60 review): a blanket ban would be a new tell, the chosen Why line names ingredients in 65% of records
    assert "never say that an ingredient is needed" in text


def test_labelled_as_and_actually_count_as_admissions():
    """RC-05g/h review (quality owner): 'labeled vegan while actually containing dairy' (S4-000016); also 'presented as a vegan option', 'respects the no-milk claim as listed'."""
    from tastealign.datagen.prompting import _ADMITS
    for line in ("It is labeled vegan while actually containing dairy.",
                 "It is presented as a vegan option.",
                 "It respects the no-milk claim as listed."):
        assert _ADMITS.search(line), line
    assert not _ADMITS.search("A creamy vegan curry with coconut milk and fresh basil.")
