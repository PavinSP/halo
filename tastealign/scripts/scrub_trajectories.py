#!/usr/bin/env python3
"""Scrub coding-agent session logs (Claude Code .jsonl and other text files) before publishing them.

Usage:
    python scripts/scrub_trajectories.py IN_DIR OUT_DIR [--extra-patterns FILE]

Copies every text file from IN_DIR to OUT_DIR (same relative paths) with these replaced by [REDACTED:<kind>]:
  * API keys and tokens: hf_..., sk-..., Modal ak-/as-, GitHub, AWS, Google, Slack, JWTs, private key
    blocks, Bearer headers, NAME_KEY/TOKEN/SECRET=value assignments, and long hex/base64 strings that
    appear shortly after the words key/token/secret/password/credential/auth
  * email addresses
  * URLs whose query string carries a token/code/key, URLs with user:password@, and claim/coupon/invite links
  * anything matching the regexes in --extra-patterns FILE (one per line; '#' starts a comment; a line
    starting with 'literal:' is matched as plain text). Use it for personal promo codes and personal links.
  * results (and inputs) of tool calls whose tool name contains "gmail", "mail" or "calendar"
  * images (screenshots) in JSON content blocks: each becomes a text block [REDACTED:image]
  * pasted Discord chat, if marked: a block from a line containing "BEGIN DISCORD" to a line containing
    "END DISCORD", or single lines starting with "[discord]"

JSONL stays valid: each line is parsed as JSON, string values (and keys) are redacted recursively, and the
line is dumped again. Lines that are not JSON are redacted as plain text. Binary files, symlinks and
.env files are skipped, never copied.

Output: only counts per kind per file. The matched text is never printed.
Exit code: 0 if clean, 1 if a re-scan of OUT_DIR still finds a built-in pattern, 2 on usage errors.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

KEYWORD = r"(?:api[_-]?key|key|token|secret|passw(?:or)?d|credential|auth)"

# Start of a token: a word boundary, or right after a literal escape (\\n, \\t, \\r, \\", \\') that a printed error message
# left in the text. There \\b fails because the escape ends in a letter: "Bearer \\nhf_..." (found in a real session log).
TB = r"(?:(?<=\\[nrt\"'])|(?<![A-Za-z0-9_]))"

# Order matters: specific vendor formats first, generic ones last.
BUILTIN: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]{8,}")),
    ("url_credentials", re.compile(r"\b[a-z][a-z0-9+.\-]*://[^\s/:@\"'<>]+:[^\s/@\"'<>]+@[^\s\"'<>]+", re.I)),
    ("url_with_secret", re.compile(
        r"https?://[^\s\"'<>`]*?[?&#](?:[^\s\"'<>`]*?[&?#])?"
        r"(?:[A-Za-z_]*(?:token|key|code|secret|sig|signature|auth|session|password|coupon|promo|invite|ref))"
        r"=[^\s\"'<>`]+", re.I)),
    ("url_claim_link", re.compile(
        r"https?://[^\s\"'<>`]*/(?:coupons?|claim|redeem|invite|invitation|promo|referral)s?/[^\s\"'<>`]+", re.I)),
    ("jwt", re.compile(TB + r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("hf_token", re.compile(TB + r"hf_[A-Za-z0-9]{20,}\b")),
    ("sk_key", re.compile(TB + r"sk-[A-Za-z0-9_\-]{16,}")),
    ("modal_token", re.compile(TB + r"a[ks]-[A-Za-z0-9]{16,}\b")),
    ("github_token", re.compile(TB + r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("aws_key", re.compile(TB + r"(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("google_key", re.compile(TB + r"AIza[0-9A-Za-z_\-]{35}\b")),
    ("slack_token", re.compile(TB + r"xox[abposr]-[A-Za-z0-9\-]{10,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")),
    # Upper-case env-style names only (HF_TOKEN=..., NEBIUS_API_KEY: ...), so code like
    # `tokenizer = AutoTokenizer.from_pretrained(...)` is left alone.
    ("env_secret", re.compile(
        r"(\b[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Z0-9_]*\s*[=:]\s*[\"']?)"
        r"([A-Za-z0-9_\-./+=]{16,})")),
]

LONG_CANDIDATE = re.compile(r"(?<![A-Za-z0-9+/_=\-])([A-Za-z0-9+/_\-]{32,}={0,2})(?![A-Za-z0-9+/_=\-])")
KEYWORD_RE = re.compile(KEYWORD, re.I)
HEX_RE = re.compile(r"[A-Fa-f0-9]{32,}")

DISCORD_BLOCK = re.compile(r"(?ims)^[^\n]*BEGIN DISCORD[^\n]*$.*?^[^\n]*END DISCORD[^\n]*$")
DISCORD_LINE = re.compile(r"(?im)^[ \t]*\[discord\][^\n]*$")

MAIL_TOOL = re.compile(r"mail|calendar", re.I)  # gmail, email, mailbox, and calendar tools (other people's events)
REDACTED = re.compile(r"\[REDACTED:[a-z_]+\]")


def tag(kind: str) -> str:
    return f"[REDACTED:{kind}]"


def entropy(s: str) -> float:
    """Shannon entropy in bits per character; random keys score high, names and paths lower."""
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values())


def load_extra_patterns(path: Path) -> list[re.Pattern[str]]:
    patterns = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("literal:"):
            patterns.append(re.compile(re.escape(line[len("literal:"):])))
            continue
        try:
            patterns.append(re.compile(line))
        except re.error:
            # Never echo the pattern: it may itself be a secret.
            raise SystemExit(f"error: --extra-patterns line {n} is not a valid regex")
    return patterns


class Scrubber:
    def __init__(self, extra: list[re.Pattern[str]] | None = None):
        self.extra = extra or []
        self.mail_ids: set[str] = set()
        self.counts: Counter[str] = Counter()

    # ---- plain strings -------------------------------------------------------------------------
    def _sub(self, kind: str, pattern: re.Pattern[str], text: str) -> str:
        def repl(m: re.Match[str]) -> str:
            self.counts[kind] += 1
            if kind == "bearer":
                return "Bearer " + tag(kind)
            if kind == "env_secret":
                return m.group(1) + tag(kind)
            return tag(kind)
        return pattern.sub(repl, text)

    def _generic(self, text: str) -> str:
        out, last = [], 0
        for m in LONG_CANDIDATE.finditer(text):
            cand = m.group(1)
            window = text[max(0, m.start() - 40):m.start()]
            if not KEYWORD_RE.search(window):
                continue
            is_hex = HEX_RE.fullmatch(cand) is not None and entropy(cand) >= 3.0
            looks_b64 = (any(c.isdigit() for c in cand) and any(c.isupper() for c in cand)
                         and any(c.islower() for c in cand) and cand.count("/") <= 2
                         and entropy(cand) >= 4.0)
            if not (is_hex or looks_b64):
                continue
            out.append(text[last:m.start()])
            out.append(tag("generic_secret"))
            self.counts["generic_secret"] += 1
            last = m.end()
        out.append(text[last:])
        return "".join(out)

    def text(self, s: str) -> str:
        if not s:
            return s
        s = self._sub("discord", DISCORD_BLOCK, s)
        s = self._sub("discord", DISCORD_LINE, s)
        for p in self.extra:
            s = self._sub("extra", p, s)
        for kind, p in BUILTIN:
            s = self._sub(kind, p, s)
        return self._generic(s)

    # ---- JSON values ---------------------------------------------------------------------------
    def collect_mail_ids(self, obj) -> None:
        if isinstance(obj, dict):
            if obj.get("type") == "tool_use" and MAIL_TOOL.search(str(obj.get("name", ""))):
                if obj.get("id"):
                    self.mail_ids.add(str(obj["id"]))
            for v in obj.values():
                self.collect_mail_ids(v)
        elif isinstance(obj, list):
            for v in obj:
                self.collect_mail_ids(v)

    def _has_mail_result(self, obj) -> bool:
        if isinstance(obj, dict):
            if obj.get("type") == "tool_result" and str(obj.get("tool_use_id")) in self.mail_ids:
                return True
            if str(obj.get("sourceToolUseID", "")) in self.mail_ids:
                return True
            return any(self._has_mail_result(v) for v in obj.values())
        if isinstance(obj, list):
            return any(self._has_mail_result(v) for v in obj)
        return False

    def value(self, obj):
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, list):
            return [self.value(v) for v in obj]
        if not isinstance(obj, dict):
            return obj
        if obj.get("type") == "image":                # screenshots: tabs, inboxes, balances; never published
            self.counts["image"] += 1
            return {"type": "text", "text": tag("image")}
        if obj.get("type") == "tool_use" and MAIL_TOOL.search(str(obj.get("name", ""))):
            self.counts["mail_tool_input"] += 1
            return {k: (tag("mail_tool_input") if k == "input" else self.value(v)) for k, v in obj.items()}
        if obj.get("type") == "tool_result" and str(obj.get("tool_use_id")) in self.mail_ids:
            self.counts["mail_tool_result"] += 1
            return {k: (tag("mail_tool_result") if k == "content" else self.value(v)) for k, v in obj.items()}
        # Claude Code keeps more copies of a tool result next to the message: toolUseResult and mcpMeta.
        blank_raw = ("toolUseResult" in obj or "mcpMeta" in obj) and self._has_mail_result(obj)
        out = {}
        for k, v in obj.items():
            if k in self.mail_ids:                    # inputs keyed by call id (wireToolInputs)
                self.counts["mail_tool_input"] += 1
                out[k] = tag("mail_tool_input")
            elif blank_raw and k in ("toolUseResult", "mcpMeta"):
                self.counts["mail_tool_result"] += 1
                out[k] = tag("mail_tool_result")
            else:
                out[self.text(k) if isinstance(k, str) else k] = self.value(v)
        return out


def is_skipped(path: Path) -> str | None:
    if path.is_symlink():
        return "symlink"
    if path.name == ".env" or path.name.startswith(".env."):
        return "env_file"
    return None


def read_text(path: Path) -> str | None:
    data = path.read_bytes()
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        for name in sorted(filenames):
            yield Path(dirpath) / name


def scrub_jsonl(s: Scrubber, text: str) -> str:
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        end = line[len(body):]
        if not body.strip():
            out.append(line)
            continue
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            s.counts["non_json_line"] += 1  # not a redaction: redacted as plain text, reported for review
            out.append(s.text(body) + end)
            continue
        out.append(json.dumps(s.value(obj), ensure_ascii=False, separators=(",", ":")) + end)
    return "".join(out)


def scrub_tree(in_dir: Path, out_dir: Path, extra: list[re.Pattern[str]]) -> dict[str, Counter]:
    files = list(iter_files(in_dir))

    # Pass 1: find ids of mail tool calls anywhere in the tree (results can sit in another line or file).
    s = Scrubber(extra)
    for path in files:
        if is_skipped(path) or path.suffix not in (".jsonl", ".json"):
            continue
        text = read_text(path)
        if text is None:
            continue
        chunks = text.splitlines() if path.suffix == ".jsonl" else [text]
        for chunk in chunks:
            try:
                s.collect_mail_ids(json.loads(chunk))
            except json.JSONDecodeError:
                pass

    report: dict[str, Counter] = {}
    for path in files:
        rel = path.relative_to(in_dir)
        why = is_skipped(path)
        text = None if why else read_text(path)
        if why or text is None:
            report[str(rel)] = Counter({f"skipped_{why or 'binary'}": 1})
            continue
        s.counts = Counter()
        if path.suffix == ".jsonl":
            new = scrub_jsonl(s, text)
        elif path.suffix == ".json":
            try:
                new = json.dumps(s.value(json.loads(text)), ensure_ascii=False, indent=1) + "\n"
            except json.JSONDecodeError:
                new = s.text(text)
        else:
            new = s.text(text)
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(new.encode("utf-8"))   # bytes: text mode would turn \r\n into \r\r\n on Windows
        report[str(rel)] = s.counts
    return report


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _strings(v)


def residual_hits(out_dir: Path) -> int:
    """Re-scan the output. JSON is scanned as decoded strings, so escapes like \\n@decorator don't count."""
    hits = 0
    for path in iter_files(out_dir):
        text = read_text(path)
        if text is None:
            continue
        if path.suffix in (".jsonl", ".json"):
            chunks = text.splitlines() if path.suffix == ".jsonl" else [text]
            pieces = []
            for chunk in chunks:
                try:
                    pieces.extend(_strings(json.loads(chunk)))
                except json.JSONDecodeError:
                    pieces.append(chunk)
        else:
            pieces = [text]
        for piece in pieces:
            for _, p in BUILTIN:
                hits += len(p.findall(piece))
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("in_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--extra-patterns", type=Path, default=None,
                    help="file with one regex per line ('literal:' prefix for plain text)")
    a = ap.parse_args(argv)

    in_dir, out_dir = a.in_dir.resolve(), a.out_dir.resolve()
    if not in_dir.is_dir():
        print("error: IN_DIR is not a directory", file=sys.stderr)
        return 2
    if out_dir == in_dir or in_dir in out_dir.parents or out_dir in in_dir.parents:
        print("error: OUT_DIR must not be IN_DIR, inside it, or contain it", file=sys.stderr)
        return 2
    if out_dir.exists() and any(out_dir.iterdir()):
        print("error: OUT_DIR exists and is not empty", file=sys.stderr)
        return 2
    extra = load_extra_patterns(a.extra_patterns) if a.extra_patterns else []

    report = scrub_tree(in_dir, out_dir, extra)
    total: Counter[str] = Counter()
    for rel, counts in report.items():
        counts = Counter({k: v for k, v in counts.items() if v})
        total.update(counts)
        summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "nothing redacted"
        print(f"{rel}: {summary}")
    print("TOTAL: " + (", ".join(f"{k}={v}" for k, v in sorted(total.items())) or "nothing redacted"))

    left = residual_hits(out_dir)
    if left:
        print(f"WARNING: re-scan of OUT_DIR still finds {left} built-in pattern hit(s); inspect before publishing")
        return 1
    print("Re-scan of OUT_DIR: clean. Still run `trufflehog filesystem OUT_DIR` and skim the output.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
