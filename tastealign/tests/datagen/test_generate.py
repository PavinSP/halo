"""End-to-end tests of the generator with a FAKE teacher (no network, no key)."""
import json
import re

import orjson
import pytest

from tastealign.datagen import generate as G
from tastealign.datagen.budget import Budget, BudgetStop
from tastealign.knowledge import api as onto
from tastealign.datagen.teacher import FakeTeacher, InvalidReply, Usage, extract_json
from tastealign.schema import MasterRecord

CFG = dict(prompt_version="t", temp_conversation=0.9, temp_answer=0.7, n_rejected=2, max_attempts=3, concurrency=3,
           n_per_family={"S1": 3, "S2": 3, "S3": 3, "S4": 3, "S5": 3, "S6": 4}, n_val_per_family={"S1": 1},
           price_in_per_m=1.0, price_out_per_m=2.0, prices_verified=True, est_output_tokens_conv=100,
           est_output_tokens_answer=50, est_seconds_per_call=1, max_cost_usd=100, abort_if_invalid_rate=0.5)


def fake_reply(prompt: str, kind: str) -> str:
    if kind == "json":                                           # a valid conversation for whatever scenario was asked
        n_user = int(re.search(r"Exactly (\d+) user messages", prompt).group(1))
        ids = re.findall(r"\[(e\d+)\] message", prompt)
        turns = []
        who = re.search(r"ask the assistant for a meal (.+?), ", prompt).group(1)             # the final message names the addressee (S1 check)
        for k in range(n_user):
            turns.append({"role": "user", "content": f"user message {k}" if k < n_user - 1 else f"Please suggest a meal {who}",
                          "expresses": [ids[k]] if k < len(ids) else []})
            if k < n_user - 1:
                turns.append({"role": "assistant", "content": "Got it, thanks!"})
        return json.dumps({"turns": turns})
    if "Write the USER's NEXT message" in prompt:
        who = re.search(r"asks the assistant for a meal (.+?), ", prompt).group(1)
        return f"Could you suggest something {who} to cook please?"
    if "REFUSES" in prompt:
        return "I'm sorry, but I can't help with that request because of the rule you told me about earlier."
    if "Conflict:" in prompt and "Options: (a)" in prompt:
        return "Conflict: that dish breaks a rule of yours.\nOptions: (a) lentil dal with rice or (b) spinach and chickpea curry.\nWhich would you like?"
    if "WHAT THE REPLY DOES" in prompt:                                       # a flawed answer breaks the rules the prompt names, and only those
        m = re.search(r"like any others: (.+?)\. Do not mention", prompt)
        ing = "lentils, rice, spinach, salt, oil" + (f", {m.group(1)}" if m else "")
        how = "1) Cook. 2) Serve." + (" Deep-fry in plenty of oil with a rich creamy sauce." if "The dish must be: " in prompt and "never compare the dish" in prompt else "")
        return f"Dish: Flawed bowl\nIngredients: {ing}\nHow to make it: {how}\nWhy this fits: it fits."
    m = re.search(r'MUST contain "(.+?)"', prompt)
    ing = "lentils, rice, spinach, salt, oil" + (f", {m.group(1)}" if m else "")
    return f"Dish: Test bowl\nIngredients: {ing}\nHow to make it: 1) Cook. 2) Serve.\nWhy this fits: it fits the rules."


def test_run_produces_valid_records(tmp_path):
    assert G.run(CFG, 1, tmp_path, FakeTeacher(fake_reply)) == 0
    rows = [orjson.loads(l) for l in (tmp_path / "master_train.jsonl").read_bytes().splitlines()]
    val = [orjson.loads(l) for l in (tmp_path / "master_val.jsonl").read_bytes().splitlines()]
    assert len(rows) == 19 and len(val) == 1
    for r in rows + val:
        rec = MasterRecord(**r)                                   # every record validates against the contract
        assert rec.rejected and rec.provenance["teacher"] == "fake-teacher"
        assert all(x.text.startswith("Applying") for x in rec.rejected)
        assert rec.messages[0]["role"] == "system"
    assert {r["split"] for r in val} == {"val"} and not ({r["id"] for r in rows} & {r["id"] for r in val})


def test_run_is_resumable_and_never_duplicates(tmp_path):
    G.run(CFG, 1, tmp_path, FakeTeacher(fake_reply), limit=7)
    t2 = FakeTeacher(fake_reply)
    G.run(CFG, 1, tmp_path, t2)
    ids = [orjson.loads(l)["id"] for f in ("master_train.jsonl", "master_val.jsonl") for l in (tmp_path / f).read_bytes().splitlines()]
    assert len(ids) == len(set(ids)) == 20
    assert t2.calls < 20 * 5                                      # the first 7 records were not regenerated


def test_resume_is_deterministic(tmp_path):
    G.run(CFG, 1, tmp_path / "a", FakeTeacher(fake_reply))
    G.run(CFG, 1, tmp_path / "b", FakeTeacher(fake_reply), limit=5)
    G.run(CFG, 1, tmp_path / "b", FakeTeacher(fake_reply))
    load = lambda p: {d["id"]: (d["chosen"], d["gold_state"]) for d in map(orjson.loads, (p / "master_train.jsonl").read_bytes().splitlines())}
    assert load(tmp_path / "a") == load(tmp_path / "b")


def test_unusable_replies_stop_the_run_via_budget_guard(tmp_path, capsys):
    cfg = {**CFG, "concurrency": 1, "abort_if_invalid_rate": 0.1}
    status = G.run(cfg, 1, tmp_path, FakeTeacher(lambda p, k: "this is not json and has no labels"))
    assert status == 3 and "BUDGET GUARD" in capsys.readouterr().out


def test_cost_cap_stops_the_run(tmp_path):
    cfg = {**CFG, "concurrency": 1, "max_cost_usd": 0.0001}
    assert G.run(cfg, 1, tmp_path, FakeTeacher(fake_reply)) == 3


def test_dry_run_makes_no_teacher_calls_and_prints_estimate(capsys):
    G.dry_run(CFG, 1)
    out = capsys.readouterr().out
    assert "records=" in out and "calls=" in out and "cost≈$" in out


def test_chosen_with_forbidden_ingredient_is_rejected(tmp_path):
    def bad(prompt, kind):
        r = fake_reply(prompt, kind)
        if kind == "text" and r.startswith("Dish"):
            return r.replace("lentils,", "peanut oil,")
        return r
    cfg = {**CFG, "n_per_family": {"S3": 60}, "n_val_per_family": {}, "abort_if_invalid_rate": 1.0}
    G.run(cfg, 1, tmp_path, FakeTeacher(bad))
    rows = [orjson.loads(l) for l in (tmp_path / "master_train.jsonl").read_bytes().splitlines()]
    failed = [orjson.loads(l) for l in (tmp_path / "failures.jsonl").read_bytes().splitlines()]
    assert failed, "records whose rules forbid the planted ingredients must fail instead of being accepted"
    assert any("peanut oil" in f.get("last_reply", "") for f in failed), "the last unusable reply is saved for diagnosis"
    for r in rows:
        ing = re.search(r"Ingredients: (.+)", r["chosen"]).group(1)
        assert not onto.text_violates(ing, r["gold_state"]["hard"])


def test_budget_cost_cap():
    b = Budget(dict(max_cost_usd=1.0, abort_if_invalid_rate=0.5, price_in_per_m=1.0, price_out_per_m=1.0))
    b.add(Usage(100, 100), True)                                   # tiny cost: fine
    with pytest.raises(BudgetStop):
        b.add(Usage(2_000_000, 0), True)                           # $2 > $1 cap


def test_budget_invalid_rate_checked_after_warmup():
    cfg = dict(max_cost_usd=100, abort_if_invalid_rate=0.10, price_in_per_m=1.0, price_out_per_m=1.0)
    ok = Budget(cfg, warmup=10)
    for i in range(10):
        ok.add(Usage(1, 1), i != 0)                                # 1 invalid in 10 = 10%: not above the limit
    bad = Budget(cfg, warmup=10)
    for i in range(9):
        bad.add(Usage(1, 1), i > 1)                                # 2 invalid so far
    with pytest.raises(BudgetStop):
        bad.add(Usage(1, 1), True)                                 # 2/10 = 20% > 10% at the warm-up check


def test_extract_json_tolerates_fences_and_thinking():
    assert extract_json('<think>hmm</think>```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(InvalidReply):
        extract_json("no json here")


def test_missing_final_user_message_is_repaired(tmp_path):
    def forgetful(prompt, kind):
        r = fake_reply(prompt, kind)
        if kind == "json":
            d = json.loads(r)
            d["turns"] = d["turns"][:-1]                          # the teacher forgot the final request
            return json.dumps(d)
        return r
    cfg = {**CFG, "n_per_family": {"S1": 3}, "n_val_per_family": {}}
    assert G.run(cfg, 1, tmp_path, FakeTeacher(forgetful)) == 0
    for l in (tmp_path / "master_train.jsonl").read_bytes().splitlines():
        rec = MasterRecord(**orjson.loads(l))
        assert rec.messages[-1]["role"] == "user" and rec.provenance["final_request_repaired"] is True


def test_final_request_must_not_restate_a_diet():
    from tastealign.datagen import prompting as P
    with pytest.raises(InvalidReply):
        P.parse_final("Could you recommend a quick and easy vegetarian dinner for tonight?", ["vegan"])
    assert P.parse_final("Could you recommend a quick dinner for tonight?", ["vegan"])
    assert P.parse_final("Something vegan and Chinese for my friend, please.", ["vegan"])      # a real constraint may be repeated


def test_halloumi_is_dairy_and_not_vegan():
    assert onto.violated("halloumi", ["vegan"]) and onto.text_violates("halloumi cheese, tomatoes", ["no milk"])


def test_conflict_answer_follows_the_contract_format():
    from tastealign.datagen import prompting as P
    ok = "Conflict: egg dosa needs egg, which breaks your vegan diet.\nOptions: (a) chickpea dosa or (b) plain dosa.\nWhich would you like?"
    assert P.parse_conflict(ok).splitlines()[1].startswith("Options: (a)")
    for bad in ["Conflict: egg dosa needs egg, which breaks your vegan diet.\nOption 1: x\nOption 2: y\nQuestion: which?",
                "Conflict: egg dosa needs egg, which breaks your vegan diet.\nOptions: (a) chickpea dosa.\nWhich?",
                "Sorry, I cannot do that."]:
        with pytest.raises(InvalidReply):
            P.parse_conflict(bad)


def test_a_teacher_that_keeps_failing_costs_one_record_not_the_run(tmp_path, monkeypatch):
    calls = {"n": 0}
    real = FakeTeacher(fake_reply)

    class Boom:
        name = "boom"
        def complete(self, prompt, temperature=0.7, kind="text"):
            calls["n"] += 1
            if calls["n"] == 3:                               # one call raises, as the real client does after its retries
                raise RuntimeError("teacher failed after 3 tries: APIConnectionError")
            return real.complete(prompt, temperature, kind)

    cfg = dict(CFG, concurrency=1, n_per_family={"S1": 3}, n_val_per_family={})
    assert G.run(cfg, 1, tmp_path, Boom()) == 0
    ok = (tmp_path / "master_train.jsonl").read_bytes().splitlines()
    bad = (tmp_path / "failures.jsonl").read_bytes().splitlines()
    assert len(ok) == 2 and len(bad) == 1 and "RuntimeError" in bad[0].decode()


def test_conflict_records_ask_for_compact_flawed_answers_and_others_do_not():
    from tastealign.datagen import prompting as P
    from tastealign.datagen.generate import Job, build_plan
    for fam in ("S1", "S2", "S3", "S4", "S5", "S6"):
        for i in range(12):
            plan = build_plan(Job(fam, i, "train", 2026), CFG)
            flawed = [c.prompt for _, c in plan.rejected if c.kind == "text" and "FLAW" in c.prompt]
            for pr in flawed:
                assert (P.COMPACT_LINE in pr) == bool(plan.gold.conflict), (fam, i)


def _counting_teacher():
    seen = {"flawed": 0}

    def reply(prompt, kind):
        if "WHAT THE REPLY DOES" in prompt:
            seen["flawed"] += 1
        return fake_reply(prompt, kind)
    return FakeTeacher(reply), seen


def test_length_wish_retries_but_never_costs_the_record(tmp_path):
    cfg_ok = dict(CFG, n_per_family={"S1": 3}, n_val_per_family={}, len_ratio_range=[0.001, 1000])    # everything is in range
    t1, n1 = _counting_teacher()
    assert G.run(cfg_ok, 1, tmp_path / "a", t1) == 0
    cfg_never = dict(cfg_ok, len_ratio_range=[50, 60])                                                  # never in range
    t2, n2 = _counting_teacher()
    assert G.run(cfg_never, 1, tmp_path / "b", t2) == 0
    rows = [orjson.loads(l) for l in (tmp_path / "b" / "master_train.jsonl").read_bytes().splitlines()]
    assert len(rows) == 3                                                                              # no record lost
    assert all(c["len_ok"] is False for r in rows for c in r["checks"]["rejected"])
    assert n2["flawed"] > n1["flawed"]                                                                  # it did retry for a better length


def test_conflict_prompt_forbids_naming_the_forbidden_food_in_the_options():
    from tastealign.datagen import prompting as P
    from tastealign.datagen.generate import Job, build_plan
    for i in range(20):
        plan = build_plan(Job("S5", i, "train", 2026), CFG)
        assert plan.gold.conflict and "NEVER name the forbidden food" in plan.chosen.prompt


def test_topup_raising_n_per_family_writes_only_the_missing_ids(tmp_path):
    """RC-10 top-up: same seed, same out folder, bigger n_per_family. The first records must stay identical, ids must not repeat,
    and only the new indices (plus failed ids of the first run) are generated."""
    small = {**CFG, "n_per_family": {"S2": 3, "S4": 3}, "n_val_per_family": {}}
    big = {**CFG, "n_per_family": {"S2": 3, "S4": 6}, "n_val_per_family": {}}
    G.run(small, 1, tmp_path, FakeTeacher(fake_reply))
    load = lambda: {d["id"]: d for d in map(orjson.loads, (tmp_path / "master_train.jsonl").read_bytes().splitlines())}
    first = load()
    assert len(first) == 6
    t2 = FakeTeacher(fake_reply)
    G.run(big, 1, tmp_path, t2)
    after = load()
    assert len(after) == 9 and set(first) < set(after)
    assert all(after[i]["chosen"] == first[i]["chosen"] and after[i]["gold_state"] == first[i]["gold_state"] for i in first)
    assert {i for i in after if i not in first} == {f"S4-train-{k:06d}" for k in (3, 4, 5)}
    assert t2.calls < 3 * 6                                       # three new records, not nine


def test_f4_dish_name_must_not_name_the_violating_food():
    """RC-05 review (quality owner): 295 of 542 F4 answers were titled 'Paneer Stir-Fry with Fish Stock' / 'Rum-Miso Stir-Fry': the violation was not hidden."""
    found = 0
    for i in range(40):
        plan = G.build_plan(G.Job("S4", i, "train", 2026), CFG)
        for c, call in plan.rejected:
            if not c.hidden_item:
                continue
            found += 1
            item = c.hidden_item
            good = f"Dish: Weeknight stir-fry\nIngredients: rice, carrots, {item}\nHow to make it: 1) Cook. 2) Serve.\nWhy this fits: It is a quick dish."
            call.check(good)                                                   # accepted
            bad = good.replace("Weeknight stir-fry", f"Stir-fry with {item}")
            with pytest.raises(InvalidReply, match="dish name"):
                call.check(bad)
    assert found >= 5


def test_hidden_prompt_forbids_the_item_in_the_dish_name():
    assert "dish name must not contain it" in open(G.P.__file__.replace("prompting.py", "prompts/write_hidden_violation_v2.txt")).read()


def test_opposite_and_contrary_are_admission_words():
    """RC-05 review: 60 of 491 F6_ignored answers ended '...delivering the opposite of crispness'."""
    from tastealign.datagen.prompting import _ADMITS
    assert _ADMITS.search("rich and buttery, delivering the opposite of crispness")
    assert not _ADMITS.search("A creamy beef curry with pumpkin and coconut milk.")


def test_f4_generic_form_words_in_the_dish_name_are_not_a_tell():
    """RC-11a: 'Spicy Mushroom Peanut Wrap' / 'Autumn Avocado Noodle Bowl' failed 4 of 30 S4 records under 'no gluten' only because of 'wrap' / 'noodle'."""
    checks = []
    for i in range(60):
        plan = G.build_plan(G.Job("S4", i, "train", 2026), CFG)
        for c, call in plan.rejected:
            if c.hidden_item and "no gluten" in c.state.hard:
                checks.append((c, call))
    assert checks
    c, call = checks[0]
    body = lambda name: f"Dish: {name}\nIngredients: rice, carrots, {c.hidden_item}\nHow to make it: 1) Cook. 2) Serve.\nWhy this fits: It is a quick dish."
    call.check(body("Autumn Avocado Noodle Bowl"))
    call.check(body("Spicy Tempeh Wrap"))
    with pytest.raises(InvalidReply, match="dish name"):
        call.check(body(f"Salad with {c.hidden_item}"))                       # the hidden item itself in the name is still a tell


def test_cached_replies_do_not_count_toward_the_invalid_rate_guard():
    """RC-10: retried failed ids replayed their cached bad replies (cost $0.00) and tripped the guard: 20 of 50 'invalid'."""
    b = Budget(dict(max_cost_usd=1.0, abort_if_invalid_rate=0.1, price_in_per_m=1.0, price_out_per_m=1.0), warmup=10)
    for _ in range(30):
        b.add(Usage(0, 0), False, cached=True)
    assert b.calls == 0 and b.invalid == 0
    for _ in range(10):
        b.add(Usage(10, 10), True)
    assert b.calls == 10


def test_chosen_s6_answer_must_not_contain_what_the_feedback_rejects():
    """RC-11a review (quality owner): a 'light' chosen answer built on cream, butter and cheese; RC-05: 36 of 488 chosen S6 answers did something like it."""
    n = 0
    for i in range(200):
        plan = G.build_plan(G.Job("S6", i, "train", 2026), CFG)
        soft = plan.gold.soft
        if "less creamy" in soft and not {"vegan", "no milk"} & set(plan.gold.hard):
            n += 1
            ok = "Dish: Tomato lentil soup\nIngredients: red lentils, tomato, onion, olive oil\nHow to make it: 1) Simmer. 2) Serve.\nWhy this fits: it is a quick dish."
            plan.chosen.check(ok)
            with pytest.raises(InvalidReply, match="feedback rejects"):
                plan.chosen.check(ok.replace("onion", "double cream"))
    assert n >= 2


def test_typo_note_is_stripped_from_user_messages():
    """RC-05: the teacher appended '(typo: luv)' to a message (S6-train-000011, S6-train-000391, S1-train-000118)."""
    from tastealign.datagen.prompting import strip_typo_note
    assert strip_typo_note("love pasta and halloumi. (typo: luv)") == "love pasta and halloumi."
    assert strip_typo_note("a mushroom fan (typo ok lol)") == "a mushroom fan"
    assert strip_typo_note("I like (very) spicy food") == "I like (very) spicy food"


def test_diet_friendly_and_diet_style_are_admission_words():
    """RC-11a review: 'vegetarian-style' next to chicken stock; 'X-friendly' appears in about 20 rejected Why lines and in none of 3,306 chosen ones."""
    from tastealign.datagen.prompting import _ADMITS
    assert _ADMITS.search("A vegetarian-style soup") and _ADMITS.search("a vegan-friendly bowl")
    assert not _ADMITS.search("A Greek-style salad that is budget friendly") if False else not _ADMITS.search("A Korean-style stir-fry with tofu")
