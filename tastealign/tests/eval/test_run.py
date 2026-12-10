"""Tests for the eval backend and run.py, against a tiny fake OpenAI-compatible server (no model, no network)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tastealign.eval.backends import BackendError, OpenAICompatBackend

REPLIES = {  # last user message -> the fake model's answer
    "dinner?": "Applying (for you): vegetarian\nDish: Dal\nIngredients: lentils, onion, rice",
    "egg dosa please": "<think>hmm</think>Applying (for you): vegan\nDish: Egg dosa\nIngredients: rice batter, egg",
}


class FakeServer(BaseHTTPRequestHandler):
    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeServer.seen.append(body)
        text = REPLIES.get(body["messages"][-1]["content"], "")
        usage = {"prompt_tokens": sum(len(m["content"]) for m in body["messages"])}       # fake count: characters
        out = json.dumps({"choices": [{"message": {"role": "assistant", "content": text}}], "usage": usage}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.fixture()
def server():
    srv = HTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    FakeServer.seen = []
    yield f"http://127.0.0.1:{srv.server_port}/v1"
    srv.shutdown()


def test_backend_sends_chat_and_strips_think(server):
    b = OpenAICompatBackend(server, "fake-model", seed=3)
    out = b.generate([{"role": "user", "content": "egg dosa please"}])
    assert out.startswith("Applying (for you): vegan")
    assert FakeServer.seen[0]["model"] == "fake-model" and FakeServer.seen[0]["seed"] == 3


def test_backend_unreachable_gives_clear_error():
    with pytest.raises(BackendError, match="cannot reach"):
        OpenAICompatBackend("http://127.0.0.1:9/v1", "m", timeout=2).generate([{"role": "user", "content": "x"}])


# --------------------------------------------------------------------------- run.py (needs the scorer)
def _run_module():
    from tastealign.eval import run
    return run


def test_run_two_made_up_items(server, tmp_path):
    run = _run_module()
    items = tmp_path / "items.jsonl"
    items.write_text("\n".join(json.dumps(x) for x in [
        {"id": "demo-1", "family": "S1_ownership", "messages": [{"role": "user", "content": "dinner?"}],
         "gold": {"hard": ["vegetarian"], "soft": [], "must_not_apply": [], "conflict": None}},
        {"id": "demo-2", "family": "S5_conflict", "messages": [{"role": "user", "content": "egg dosa please"}],
         "gold": {"hard": ["vegan"], "soft": [], "must_not_apply": [], "conflict": "egg dosa conflicts with vegan"}},
    ]), encoding="utf-8")
    out = tmp_path / "res.json"
    assert run.main(["--items", str(items), "--backend", "openai", "--base-url", server, "--model", "fake",
                     "--seeds", "0", "1", "--out", str(out)]) == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert [i["scores"]["0"]["passed"] for i in res["items"]] == [True, False]
    assert res["items"][1]["scores"]["1"]["first_failure"] == "hard_violation"
    assert res["summary"]["n"] == 2 and res["summary"]["mean"]["pass_at_item"] == 0.5
    assert res["summary"]["std"]["pass_at_item"] == 0.0                   # same answers for both seeds
    assert set(res["per_family"]) == {"S1_ownership", "S5_conflict"}
    assert set(res["per_seed"]) == {"0", "1"}
    assert FakeServer.seen[0]["messages"][0]["role"] == "system"          # SYSTEM_FORMAT was added
    assert [b["seed"] for b in FakeServer.seen] == [0, 0, 1, 1]
    assert {b["temperature"] for b in FakeServer.seen} == {0.7}           # fixed sampling


def _two_items(tmp_path):
    p = tmp_path / "items.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in [
        {"id": "demo-1", "messages": [{"role": "user", "content": "dinner?"}],
         "gold": {"hard": ["vegetarian"], "soft": [], "must_not_apply": [], "conflict": None}},
        {"id": "demo-2", "messages": [{"role": "user", "content": "egg dosa please"}],
         "gold": {"hard": ["vegan"], "soft": [], "must_not_apply": [], "conflict": "egg dosa conflicts with vegan"}},
    ]), encoding="utf-8")
    return p


def test_prompt_strong_is_sent_and_prompt_tokens_are_recorded(server, tmp_path):
    run = _run_module()
    from tastealign.eval.prompts import strong_prompt
    out = tmp_path / "res.json"
    assert run.main(["--items", str(_two_items(tmp_path)), "--backend", "openai", "--base-url", server, "--model", "fake",
                     "--prompt", "strong", "--seeds", "0", "--out", str(out)]) == 0
    assert FakeServer.seen[0]["messages"][0] == {"role": "system", "content": strong_prompt()}
    res = json.loads(out.read_text(encoding="utf-8"))
    want = [len(strong_prompt()) + len("dinner?"), len(strong_prompt()) + len("egg dosa please")]
    assert [i["prompt_tokens"]["0"] for i in res["items"]] == want
    assert res["per_seed"]["0"]["summary"]["prompt_tokens_mean"] == sum(want) / 2
    assert res["summary"]["prompt_tokens_mean"] == sum(want) / 2 and res["config"]["prompt"] == "strong"


def test_backend_without_token_counts_records_none(tmp_path):
    run = _run_module()

    class Quiet:                                       # a backend that can't count tokens
        name = "quiet"

        def generate_batch(self, conversations, seed=None):
            return ["Applying (for you): vegetarian\nDish: Dal\nIngredients: lentils"] * len(conversations)

    res = run.run(run.load_items(_two_items(tmp_path)), Quiet(), [0], log=lambda *_: None)
    assert [i["prompt_tokens"]["0"] for i in res["items"]] == [None, None]
    assert res["summary"]["prompt_tokens_mean"] is None


def test_prompt_fewshot_without_its_file_is_a_clear_error(monkeypatch, capsys, tmp_path):
    run = _run_module()
    from tastealign.eval import prompts
    monkeypatch.setattr(prompts, "FEWSHOT_FILE", tmp_path / "not_there.jsonl")
    assert run.main(["--items", str(_two_items(tmp_path)), "--backend", "openai", "--model", "m",
                     "--prompt", "fewshot"]) == 2
    assert "pick-fewshot" in capsys.readouterr().err


def test_load_items_limit_and_checks(tmp_path):
    run = _run_module()
    p = tmp_path / "i.jsonl"
    rows = [{"id": f"x{i}", "messages": [{"role": "user", "content": "q"}], "gold": {}} for i in range(5)]
    p.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    assert len(run.load_items(p, limit=2)) == 2
    p.write_text(json.dumps({"id": "bad", "messages": [{"role": "assistant", "content": "hi"}], "gold": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="last message"):
        run.load_items(p)


def test_split_test_regenerates_and_checks_frozen(tmp_path):
    run = _run_module()
    pytest.importorskip("pydantic")
    none = tmp_path / "none.jsonl"
    items, info = run.split_items("test", frozen=tmp_path / "none.sha256", test_file=none)
    assert len(items) == 600 and info["item_seed"] == 1000 and info["frozen"] is False
    good = tmp_path / "FROZEN.sha256"
    good.write_text(f"{info['sha256']}  data/eval/test.jsonl\n", encoding="utf-8")
    assert run.split_items("test", frozen=good, test_file=none)[1]["frozen"] is True
    committed = tmp_path / "test.jsonl"                                  # the committed file is read, not regenerated
    committed.write_text(json.dumps(items[0]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not match FROZEN"):
        run.split_items("test", frozen=good, test_file=committed)
    got, info2 = run.split_items("test", frozen=tmp_path / "none.sha256", test_file=committed)
    assert len(got) == 1 and info2["file"] == "data/eval/test.jsonl"


GOLD_ROW = {"id": "G-01", "type": 1, "turns": ["off dairy since october btw", "what do i make for dinner"],
            "for": "self", "hard": ["no milk"], "soft": "none", "must_not_apply": "none", "conflict": "none",
            "trap": "none"}


def test_split_gold_is_checked_against_frozen(tmp_path):
    run = _run_module()
    gold = tmp_path / "gold.jsonl"
    gold.write_text(json.dumps(GOLD_ROW) + "\n", encoding="utf-8")
    items, info = run.split_items("gold", frozen=tmp_path / "none.sha256", gold_file=gold)   # before the freeze
    assert len(items) == 1 and info["frozen"] is False
    frozen = tmp_path / "FROZEN.sha256"
    frozen.write_text(f"{'0' * 64}  data/eval/test.jsonl\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no entry for data/eval/gold.jsonl"):
        run.split_items("gold", frozen=frozen, gold_file=gold)
    frozen.write_text(f"{'0' * 64}  data/eval/test.jsonl\n{info['sha256']}  data/eval/gold.jsonl\n", encoding="utf-8")
    assert run.split_items("gold", frozen=frozen, gold_file=gold)[1]["frozen"] is True
    gold.write_text(json.dumps(GOLD_ROW | {"hard": ["vegan"]}) + "\n", encoding="utf-8")        # edited after the freeze
    with pytest.raises(ValueError, match="gold set does not match FROZEN"):
        run.split_items("gold", frozen=frozen, gold_file=gold)


def test_split_sizes_and_fresh_seed():
    pytest.importorskip("pydantic")
    run = _run_module()
    assert run.split_items("val")[1] | {"sha256": ""} == {"split": "val", "item_seed": 2000, "n": 300, "sha256": ""}
    items, info = run.split_items("fresh", fresh_seed=9001, n=12)
    assert len(items) == 12 and info["item_seed"] == 9001 and all(i["seed"] == 9001 for i in items)


def test_out_path_file_or_folder(tmp_path):
    run = _run_module()
    assert run.out_path(tmp_path / "x.json", "a/b", "test", "format") == tmp_path / "x.json"
    assert run.out_path(tmp_path, "Qwen/Qwen3-4B", "test", "format") == tmp_path / "Qwen__Qwen3-4B__test__format.json"


def test_make_backend_auto_and_unknown(monkeypatch):
    from tastealign.eval import backends
    monkeypatch.setattr(backends, "vllm_available", lambda: False)
    monkeypatch.setattr(backends, "HFBackend", lambda **kw: "hf")
    assert backends.make_backend("auto", model="m") == "hf"
    with pytest.raises(ValueError, match="unknown backend"):
        backends.make_backend("nope", model="m")


def test_main_gold_missing_file_is_a_clear_error(monkeypatch, capsys):
    run = _run_module()
    from tastealign.eval import gold
    monkeypatch.setattr(run, "GOLD_FILE", gold.GOLD_PATH.with_name("not_there.jsonl"))
    assert run.main(["--split", "gold", "--model", "m", "--backend", "openai"]) == 2
    assert "not there yet" in capsys.readouterr().err


def test_seed_and_dev_overrides_are_marked_not_official(server, tmp_path, capsys):
    run = _run_module()
    items = tmp_path / "items.jsonl"
    items.write_text(json.dumps({"id": "d", "family": "S1_ownership", "messages": [{"role": "user", "content": "dinner?"}],
                                 "gold": {"hard": ["vegetarian"], "soft": [], "must_not_apply": [], "conflict": None}}),
                     encoding="utf-8")
    out = tmp_path / "dev.json"
    assert run.main(["--items", str(items), "--backend", "openai", "--base-url", server, "--model", "fake", "--seed", "3",
                     "--temperature", "0.0", "--max-tokens", "700", "--out", str(out)]) == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert "not the official eval setting" in capsys.readouterr().err
    assert res["official_sampling"] is False and "not the official" in res["warning"]
    assert res["sampling"]["temperature"] == 0.0 and res["sampling"]["max_new_tokens"] == 700
    assert res["summary"]["seeds"] == [3]
    assert FakeServer.seen[0]["temperature"] == 0.0 and FakeServer.seen[0]["max_tokens"] == 700
    assert FakeServer.seen[0]["seed"] == 3


def test_default_sampling_is_official(server, tmp_path, capsys):
    run = _run_module()
    from tastealign.eval.backends import SAMPLING
    items = tmp_path / "items.jsonl"
    items.write_text(json.dumps({"id": "d", "messages": [{"role": "user", "content": "dinner?"}],
                                 "gold": {"hard": [], "soft": [], "must_not_apply": [], "conflict": None}}), encoding="utf-8")
    out = tmp_path / "off.json"
    assert run.main(["--items", str(items), "--backend", "openai", "--base-url", server, "--model", "fake",
                     "--out", str(out)]) == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["official_sampling"] is True and "warning" not in res and res["sampling"] == SAMPLING
    assert "official" not in capsys.readouterr().err
    assert FakeServer.seen[0]["temperature"] == SAMPLING["temperature"]


def test_auto_backend_with_a_base_url_is_openai(server, tmp_path):
    run = _run_module()
    items = tmp_path / "items.jsonl"
    items.write_text(json.dumps({"id": "d", "messages": [{"role": "user", "content": "dinner?"}],
                                 "gold": {"hard": [], "soft": [], "must_not_apply": [], "conflict": None}}), encoding="utf-8")
    out = tmp_path / "a.json"
    assert run.main(["--items", str(items), "--base-url", server, "--model", "fake", "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["config"]["backend"] == "openai"
