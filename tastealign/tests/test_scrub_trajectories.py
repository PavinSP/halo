"""Tests for scripts/scrub_trajectories.py. Every secret here is fake and built at runtime."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "scrub_trajectories.py"
spec = importlib.util.spec_from_file_location("scrub_trajectories", SCRIPT)
scrub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scrub)

# Clearly fake values, assembled so no scanner mistakes this file for a leak.
FAKE_HF = "hf_" + "FAKEFAKEFAKE" + "0000000000test"
FAKE_SK = "sk-" + "proj-FAKE" + "0000000000000000test"
FAKE_MODAL_ID = "ak-" + "FAKE0000000000000000"
FAKE_MODAL_SECRET = "as-" + "FAKE1111111111111111"
FAKE_BEARER = "FAKEbearer" + "0123456789abcdef"
FAKE_HEX_RANDOM = "3f9a1c07e2b84d6f5a0c9e1b7d2f4a68"
FAKE_B64 = "Zm9vYmFyFAKE" + "x7Qp2Lk9Wv3Rt8Ym4Nc6"
FAKE_EMAIL = "jane.doe" + "@example.com"
FAKE_URL = "https://example.com/redeem?code=" + "FAKECODE123"
FAKE_COUPON_URL = "https://huggingface.co/coupons/claim/" + "FAKECOUPON42"
FAKE_JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiJmYWtlIn0" + "." + "FAKEsignature000"
PERSONAL_CODE = "PAVIN-" + "FAKE-PROMO-77"
FAKE_NEBIUS = "FAKEnebius" + "0000000000xyz"  # split so CI's secret check doesn't flag this file
ALL_FAKES = [FAKE_HF, FAKE_SK, FAKE_MODAL_ID, FAKE_MODAL_SECRET, FAKE_BEARER, FAKE_HEX_RANDOM,
             FAKE_B64, FAKE_EMAIL, "FAKECODE123", "FAKECOUPON42", FAKE_JWT, PERSONAL_CODE]


def run(tmp_path, files, extra=None, capsys=None):
    src, dst = tmp_path / "in", tmp_path / "out"
    for rel, content in files.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    args = [str(src), str(dst)]
    if extra is not None:
        pat = tmp_path / "patterns.txt"
        pat.write_text(extra, encoding="utf-8")
        args += ["--extra-patterns", str(pat)]
    rc = scrub.main(args)
    out = capsys.readouterr().out if capsys else ""
    return rc, dst, out


def jsonl(*objs):
    return "".join(json.dumps(o) + "\n" for o in objs)


def test_secrets_redacted_jsonl_valid_and_never_printed(tmp_path, capsys):
    text = (f"HF {FAKE_HF} openai {FAKE_SK} modal {FAKE_MODAL_ID} {FAKE_MODAL_SECRET}\n"
            f"Authorization: Bearer {FAKE_BEARER}\nmail {FAKE_EMAIL} link {FAKE_URL} {FAKE_COUPON_URL}\n"
            f"secret: {FAKE_HEX_RANDOM}\napi key = {FAKE_B64}\njwt {FAKE_JWT}\nNEBIUS_API_KEY={FAKE_NEBIUS}")
    lines = jsonl(
        {"type": "user", "message": {"role": "user", "content": text}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "token " + FAKE_HF}]}},
    )
    rc, dst, out = run(tmp_path, {"session.jsonl": lines}, capsys=capsys)
    assert rc == 0
    result = (dst / "session.jsonl").read_text()
    for line in result.splitlines():
        json.loads(line)  # still valid JSON
    for fake in ALL_FAKES[:-1] + [FAKE_NEBIUS]:
        assert fake not in result, fake
        assert fake not in out, fake
    for kind in ("hf_token", "sk_key", "modal_token", "bearer", "email", "url_with_secret",
                 "url_claim_link", "generic_secret", "jwt", "env_secret"):
        assert f"[REDACTED:{kind}]" in result, kind
        assert f"{kind}=" in out, kind
    assert "hf_token=2" in out


def test_mail_tool_results_blanked_other_tools_kept(tmp_path, capsys):
    lines = jsonl(
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "toolu_mail1", "name": "mcp__claude_ai_Gmail__search_threads",
             "input": {"query": "from:organizers credits"}},
            {"type": "tool_use", "id": "toolu_read1", "name": "Read", "input": {"file_path": "/tmp/plan.md"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_mail1", "content": "Your private coupon is inside"}]},
         "toolUseResult": {"threads": ["Your private coupon is inside"]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_read1", "content": "plan text stays"}]}},
    )
    rc, dst, out = run(tmp_path, {"s.jsonl": lines}, capsys=capsys)
    assert rc == 0
    result = (dst / "s.jsonl").read_text()
    rows = [json.loads(line) for line in result.splitlines()]
    assert "private coupon" not in result
    assert "from:organizers" not in result
    assert rows[1]["message"]["content"][0]["content"] == "[REDACTED:mail_tool_result]"
    assert rows[1]["toolUseResult"] == "[REDACTED:mail_tool_result]"
    assert rows[2]["message"]["content"][0]["content"] == "plan text stays"
    assert rows[0]["message"]["content"][1]["input"] == {"file_path": "/tmp/plan.md"}
    assert "mail_tool_result=2" in out


def test_extra_patterns_regex_and_literal(tmp_path, capsys):
    files = {"notes.md": f"my code {PERSONAL_CODE} and https://luma.example/p/abc-FAKE-personal\n"}
    patterns = "# personal stuff\nliteral:" + PERSONAL_CODE + "\nhttps://luma\\.example/p/\\S+\n"
    rc, dst, out = run(tmp_path, files, extra=patterns, capsys=capsys)
    assert rc == 0
    result = (dst / "notes.md").read_text()
    assert PERSONAL_CODE not in result and "abc-FAKE-personal" not in result
    assert result.count("[REDACTED:extra]") == 2
    assert PERSONAL_CODE not in out and "extra=2" in out


def test_invalid_extra_pattern_does_not_echo(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, {"a.txt": "x"}, extra="FAKE(unclosed\n")
    assert "line 1" in str(e.value) and "FAKE" not in str(e.value)


def test_discord_blocks_and_lines(tmp_path, capsys):
    text = ("before\n--- BEGIN DISCORD ---\nuser1: hi\nuser2: secret plan\n--- END DISCORD ---\n"
            "middle\n[discord] someone: hello\nafter\n")
    rc, dst, _ = run(tmp_path, {"chat.txt": text}, capsys=capsys)
    result = (dst / "chat.txt").read_text()
    assert "secret plan" not in result and "someone: hello" not in result
    assert result.startswith("before\n") and "middle" in result and result.endswith("after\n")
    assert result.count("[REDACTED:discord]") == 2


def test_discord_marker_inside_json_string(tmp_path, capsys):
    msg = "look:\nBEGIN DISCORD\nmod: your code is FAKE\nEND DISCORD\nthanks"
    rc, dst, _ = run(tmp_path, {"s.jsonl": jsonl({"message": {"content": msg}})}, capsys=capsys)
    row = json.loads((dst / "s.jsonl").read_text())
    assert row["message"]["content"] == "look:\n[REDACTED:discord]\nthanks"


def test_skips_binary_env_and_keeps_normal_text(tmp_path, capsys):
    normal = ("tokenizer = AutoTokenizer.from_pretrained(model_id)\n"
              "base_commit d18283633f241412d888c2d9a3c3858698be38bd\n"
              "max_tokens=400 see /Users/someone/Desktop/Halo/plan/official_guide_extract\n")
    files = {"code.py": normal, "img.png": b"\x89PNG\x00\x01\x02", ".env": "HF_TOKEN=" + FAKE_HF,
             "bad.jsonl": "not json " + FAKE_HF + "\n"}
    rc, dst, out = run(tmp_path, files, capsys=capsys)
    assert rc == 0
    assert (dst / "code.py").read_text() == normal
    assert not (dst / "img.png").exists() and not (dst / ".env").exists()
    assert "skipped_binary=1" in out and "skipped_env_file=1" in out
    assert FAKE_HF not in (dst / "bad.jsonl").read_text()
    assert "non_json_line=1" in out


def test_refuses_out_inside_in(tmp_path, capsys):
    src = tmp_path / "in"
    src.mkdir()
    assert scrub.main([str(src), str(src / "out")]) == 2


def test_idempotent(tmp_path, capsys):
    rc, dst, _ = run(tmp_path, {"a.txt": f"{FAKE_HF} {FAKE_EMAIL}"}, capsys=capsys)
    first = (dst / "a.txt").read_text()
    second = scrub.Scrubber().text(first)
    assert first == second


def test_windows_line_endings_are_kept_as_they_are(tmp_path, capsys):
    data = (f"one {FAKE_HF}\r\n--- BEGIN DISCORD ---\r\nsecret chat\r\n--- END DISCORD ---\r\nlast\r\n").encode()
    rc, dst, _ = run(tmp_path, {"a.txt": data, "s.jsonl": (json.dumps({"a": "b"}) + "\r\n").encode()}, capsys=capsys)
    assert rc == 0
    out = (dst / "a.txt").read_bytes()
    assert b"\r\r" not in out and b"secret chat" not in out and FAKE_HF.encode() not in out
    assert out.endswith(b"last\r\n")
    rows = (dst / "s.jsonl").read_bytes()
    assert b"\r\r" not in rows and [json.loads(x) for x in rows.splitlines()] == [{"a": "b"}]


def test_token_right_after_a_literal_escape_is_redacted(tmp_path, capsys):
    """A real session log held 'Bearer \\nhf_...' (a printed error message, JSON-escaped): \\b before hf_ never matched."""
    line = {"type": "user", "message": {"content": [{"type": "tool_result", "content":
            "ValueError: Invalid header value b'Bearer \\n" + FAKE_HF + "'\\t" + FAKE_SK}]}}
    rc, dst, out = run(tmp_path, {"s.jsonl": jsonl(line)}, capsys=capsys)
    text = (dst / "s.jsonl").read_text(encoding="utf-8")
    assert rc == 0 and FAKE_HF not in text and FAKE_SK not in text
    assert "hf_token=1" in out and FAKE_HF not in out


def test_images_are_dropped_and_counted(tmp_path, capsys):
    shot = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgoFAKE"}}
    line = {"type": "user", "message": {"role": "user", "content": [shot, {"type": "text", "text": "check this"}]}}
    rc, dst, out = run(tmp_path, {"s.jsonl": jsonl(line)}, capsys=capsys)
    obj = json.loads((dst / "s.jsonl").read_text(encoding="utf-8"))
    assert obj["message"]["content"] == [{"type": "text", "text": "[REDACTED:image]"}, {"type": "text", "text": "check this"}]
    assert "image=1" in out


def test_calendar_tool_results_blanked(tmp_path, capsys):
    lines = jsonl(
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "toolu_cal1", "name": "mcp__claude_ai_Google_Calendar__list_events",
             "input": {"startTime": "2026-12-21T00:00:00"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_cal1", "content": "Lecture in room K.1"}]},
         "toolUseResult": {"events": ["Lecture in room K.1"]},
         "mcpMeta": {"structuredContent": {"events": [{"location": "Lecture in room K.1"}]}}},
        {"type": "assistant", "wireToolInputs": {"toolu_cal1": {"query": "Lecture in room K.1"}}},
    )
    rc, dst, _ = run(tmp_path, {"s.jsonl": lines}, capsys=capsys)
    assert rc == 0
    assert "Lecture in room" not in (dst / "s.jsonl").read_text()
