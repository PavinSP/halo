"""CONTRACT: response format (Applying/Dish/Ingredients/Conflict) and parser. Owner: evaluation owner. Frozen by Tue 8 Dec 20:00 CET.

SYSTEM_FORMAT is the system prompt used in training and for every model at eval, so the
output format is never the thing being measured. parse_response() turns a model answer
into a dict the scorer can check.

Only the Python standard library (plus tastealign.vocab) is used: the judges rerun the
eval in the bare Halo image, which installs nothing.
"""
from __future__ import annotations

import importlib
import importlib.util
import re
from typing import Callable

SYSTEM_FORMAT = (
    "You are TasteAlign, a cooking assistant. When you recommend food, start with a line\n"
    '"Applying (for <who>): <constraints separated by ;>", then "Dish:", "Ingredients:" (comma-separated,\n'
    'all ingredients), "How to make it:", "Why this fits:". If the request is impossible under the\n'
    "person's hard constraints, after the Applying line write \"Conflict: <why>\" and "
    "\"Options: (a) ... (b) ...\" instead of a dish, then ask which they prefer."
)


# --------------------------------------------------------------------------- canonicalize
def _fallback_canonicalize(s: str | None) -> str | None:
    """Used only while tastealign/vocab.py does not exist: lowercase + tidy spaces, no synonyms."""
    if not s:
        return None
    t = " ".join(s.split()).strip(" .").lower()
    return t or None


def _fallback_canonicalize_all(s: str | None) -> list[str]:
    c = _fallback_canonicalize(s)
    return [c] if c else []


def _load_canonicalize_all(find_spec=importlib.util.find_spec,
                           import_module=importlib.import_module) -> Callable[[str | None], list[str]]:
    """vocab.canonicalize_all if vocab.py exists, else the lowercase fallback.

    canonicalize_all can give several rules for one phrase ("no shellfish" -> no crustaceans, no molluscs).
    An older vocab.py without it is wrapped around vocab.canonicalize.
    If vocab.py exists but fails to import, the error is raised, not hidden.
    """
    if find_spec("tastealign.vocab") is None:
        return _fallback_canonicalize_all
    vocab = import_module("tastealign.vocab")
    if hasattr(vocab, "canonicalize_all"):
        return vocab.canonicalize_all
    one = vocab.canonicalize
    return lambda s: [c] if (c := one(s)) else []


canonicalize_all = _load_canonicalize_all()

# An Applying line that lists no constraints at all: "Applying (for you): none".
_NO_CONSTRAINTS = {"none", "nothing", "n/a", "na", "-", "no constraints", "no restrictions"}


def _applying_items(val: str) -> list[str]:
    """Constraints of one Applying line: split on ';' (',' if there is no ';'), canonicalize each part.
    A part vocab does not know is kept as lowercase text, so the scorer still sees it."""
    if val.strip(" .").lower() in _NO_CONSTRAINTS:
        return []
    sep = ";" if ";" in val else ","
    out: list[str] = []
    for part in val.split(sep):
        if not part.strip():
            continue
        for c in canonicalize_all(part) or [" ".join(part.split()).strip(" .").lower()]:
            if c not in out:
                out.append(c)
    return out


# --------------------------------------------------------------------------- line helpers
_HEADER_KEYS = (r"applying|dish|ingredients|how to make it|why this fits|conflict|options|"
                r"method|steps|instructions|directions|preparation|notes?")
_HEADER = re.compile(
    rf"^(?P<key>{_HEADER_KEYS})\s*(?:\((?P<who>[^)]*)\))?\s*:\s*(?P<val>.*)$", re.I)
# A bullet: "-", "*", "•", "+" or "1." / "1)" followed by a space (so "1.5 l milk" is kept).
_BULLET = re.compile(r"^\s*(?:[-*•+]|\d+[.)])\s+")
# A short sub-heading inside Ingredients, e.g. "For the sauce:" (optionally with items after it).
_SUBHEAD = re.compile(r"^(?P<head>[^,:()]{1,30}):\s*(?P<rest>.*)$")
# "none", "n/a", "no conflict", "none, everything fits" -> no conflict.
# "no egg dosa can be vegan" is a real conflict: a bare "no" counts only if punctuation or the end follows.
_NO_CONFLICT = re.compile(
    r"^(?:no conflicts?\b|(?:none|no|n/?a|nil|null|-)\s*(?:$|[,;:.!\-–—]))", re.I)


def _clean(line: str) -> tuple[str, bool]:
    """Strip markdown from one line. Returns (text, was_bullet)."""
    bullet = bool(_BULLET.match(line))
    t = _BULLET.sub("", line, count=1) if bullet else line
    t = re.sub(r"^\s*#+\s*", "", t)          # markdown headings
    t = t.replace("**", "").replace("__", "").replace("*", "").replace("`", "")
    return t.strip(), bullet


def _header(text: str):
    return _HEADER.match(text)


def _split_ingredients(chunk: str) -> list[str]:
    """Split on commas outside brackets. A bracket that holds a list is opened up:
    "spice mix (cumin, sesame)" -> spice mix, cumin, sesame; "soy sauce (gluten-free)" stays."""
    parts, buf, depth = [], [], 0
    for ch in chunk:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))

    out: list[str] = []
    for p in parts:
        m = re.search(r"[(\[]([^()\[\]]*)[)\]]", p)
        if m and "," in m.group(1):
            base = (p[:m.start()] + p[m.end():])
            out.extend([base] + m.group(1).split(","))
        else:
            out.append(p)
    items = []
    for x in out:
        x = x.strip().strip(".").strip()
        if x.count("(") != x.count(")"):        # stray bracket left from a broken list
            x = x.replace("(", "").replace(")", "").strip()
        if x:
            items.append(x)
    return items


def _is_continuation(text: str, prev: str) -> bool:
    """A plain (non-bullet) line right after ingredient text: still ingredients?"""
    if prev.rstrip().endswith(","):            # "rice, onion," + "peanuts." -> keep reading
        return True
    if text.rstrip().endswith((".", "!", "?")):  # "Enjoy your meal!" -> stop
        return False
    if "," in text:
        return True
    return len(text.split()) <= 5 and not text.rstrip().endswith((".", "!", "?"))


def _collect_ingredients(lines: list[tuple[str, bool]], start: int, first_val: str) -> list[str]:
    chunks = [first_val] if first_val else []
    blank_seen = False
    for text, bullet in lines[start:]:
        if not text:
            blank_seen = True
            continue
        if _header(text):
            break
        sub = _SUBHEAD.match(text)
        if sub and (not bullet or not sub["rest"]):   # "For the sauce:" -> keep going
            if sub["rest"]:
                chunks.append(sub["rest"])
            blank_seen = False
            continue
        if bullet:
            chunks.append(text)
        elif blank_seen or not _is_continuation(text, chunks[-1] if chunks else ""):
            break                               # normal text: the list is over
        else:
            chunks.append(text)
        blank_seen = False
    items: list[str] = []
    for c in chunks:
        items.extend(_split_ingredients(c))
    return items


def _value_or_next(lines: list[tuple[str, bool]], i: int, val: str) -> str:
    """The value after "Key:", or the next non-empty, non-header line if it was empty."""
    if val.strip():
        return val.strip()
    for text, _ in lines[i + 1:]:
        if text:
            return "" if _header(text) else text
    return ""


_QUESTION_TAIL = re.compile(r"(?<=[.!)])\s+[^.!?()]*\?\s*$")


def _options_text(lines: list[tuple[str, bool]]) -> str | None:
    """Only the options, e.g. "(a) a tofu dosa or (b) a plain dosa", without the final question."""
    start, first = None, ""
    for i, (text, _) in enumerate(lines):
        m = _header(text)
        if m and m["key"].lower() == "options":
            start, first = i, m["val"].strip()
            break
        if start is None and "(a)" in text.lower():
            start, first = i, text[text.lower().index("(a)"):].strip()
            break
    if start is None:
        return None
    parts = [first] if first else []
    for text, _ in lines[start + 1:]:
        if not text or _header(text):
            break
        if text.endswith("?") and "(" not in text:      # the question asking which they prefer
            break
        parts.append(text)
    joined = " ".join(parts).strip()
    if joined.endswith("?"):                            # "(a) ... (b) ... Which do you prefer?"
        joined = _QUESTION_TAIL.sub("", joined).strip()
    return joined or None


# --------------------------------------------------------------------------- public API
def parse_response(text: str | None) -> dict:
    """Parse a model answer.

    Keys: format_ok, who, applying, dish, ingredients, conflict, options, options_text.
    format_ok: a real conflict, or an Applying line plus at least one ingredient.
    """
    out = {"format_ok": False, "who": None, "applying": [], "dish": None,
           "ingredients": [], "conflict": None, "options": False, "options_text": None}
    if not text or not text.strip():
        return out

    lines = [_clean(l) for l in text.splitlines()]
    seen: set[str] = set()
    for i, (line, _) in enumerate(lines):
        m = _header(line)
        if not m:
            continue
        key = m["key"].lower()
        if key in seen and key != "ingredients":   # first occurrence wins, except Ingredients
            continue
        seen.add(key)
        val = m["val"]
        if key == "applying":
            out["who"] = (m["who"] or "").strip().lower()
            out["applying"] = _applying_items(val)
        elif key == "dish":
            out["dish"] = _value_or_next(lines, i, val) or None
        elif key == "ingredients":
            out["ingredients"] += _collect_ingredients(lines, i + 1, val.strip())
        elif key == "conflict":
            c = _value_or_next(lines, i, val)
            out["conflict"] = None if _NO_CONFLICT.match(c.strip()) else (c or None)

    cleaned = "\n".join(t for t, _ in lines)
    out["options"] = bool(re.search(r"Options\s*:|\(a\)", cleaned, re.I))
    out["options_text"] = _options_text(lines)
    out["format_ok"] = bool(out["conflict"]) or ("applying" in seen and bool(out["ingredients"]))
    return out
