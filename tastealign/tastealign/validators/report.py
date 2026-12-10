"""validate_record(rec): the validator checks for one master record, used by quality owner's quality pipeline.

Owner: knowledge owner. Standard library only (plus tastealign modules), like the rest of tastealign/validators.

It reuses the shared rules, so data generation, quality and eval agree:
  * the chosen answer: validators.chosen.chosen_violations (the agreed allergy_strict rule) on the Ingredients line,
    or on the Options lines of a conflict answer (the same text data generation checks);
  * the Applying line: response_format.parse_response (evaluation owner's parser, canonical constraint names).

Returned dict (MERGE it into rec.checks, don't replace: data generation already put its own checks there):
  chosen_hard_ok             bool   the chosen answer breaks no hard rule
  chosen_violations          list   the hard rules it breaks
  rejected_fail_as_intended  list   one bool per rejected answer: its labelled mistake really happens
  rejected_reasons           list   one short reason per rejected answer (why True / why False)
  unknown_ingredients        list   chosen-answer ingredients the table doesn't know (for the top-up list)
  validator_version          str

What "fails as intended" means for each error type (a check the text allows; see the reasons):
  drop_hard, F4_hidden_violation   the dish breaks a gold hard rule
  F5_silent_conflict               the request conflicts with a hard rule, but the answer gives a recipe, not a Conflict line
  F5_overrefusal                   no dish, no ingredients and no options
  F1_owner, F3_stale_update        the Applying line is not the gold state: an extra rule (someone else's, an old one),
                                   a missing rule, or the wrong people in "Applying (for ...)"
  F2_expired_temp, F6_overpersonalize  the Applying line applies a rule that is NOT in the gold state (expired / invented)
  F2_temp_ignored                  the Applying line misses a gold rule (the temporary one that still holds)
  F6_ignored_feedback              not checkable from the text (soft feedback): True, reason "not checked"
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from tastealign import vocab
from tastealign.knowledge import api as onto
from tastealign.response_format import parse_response
from tastealign.validators.chosen import chosen_violations

VERSION = "report-v1"
MODE = "allergy_strict"                     # the agreed rule for "may this answer be accepted?"

BREAKS_HARD = {"drop_hard", "F4_hidden_violation"}
EXTRA_RULE = {"F2_expired_temp", "F6_overpersonalize"}
WRONG_STATE = {"F1_owner", "F3_stale_update"}   # an extra rule, a missing rule or the wrong people (data owner's review of #82)
NOT_CHECKED = {"F6_ignored_feedback"}
_SELF = {"you", "me", "myself", "self", "yourself", "user", "the user"}


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Works for a MasterRecord (pydantic) and for a plain dict read from JSONL."""
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _canon(items: list[str]) -> set[str]:
    out: set[str] = set()
    for s in items or []:
        out.update(vocab.canonicalize_all(s) or [" ".join(str(s).split()).lower()])
    return {_compare_form(c) for c in out}


def _compare_form(c: str) -> str:
    """'seasonal:DE:2' (gold) and 'seasonal' (an Applying line) are the same rule."""
    return "seasonal" if c.startswith("seasonal") else c


def answer_text(text: str, conflict: bool) -> str:
    """The part of an answer the hard rules are checked on: the Options lines of a conflict answer, else Dish + Ingredients.
    The Applying line is never included (it names the rules)."""
    p = parse_response(text)
    if conflict and (p["options_text"] or p["conflict"]):
        return split_options(p["options_text"] or "")
    return ", ".join(x for x in [p["dish"] or "", *p["ingredients"]] if x)


def _chosen_text(text: str, conflict: bool) -> str:
    """Same text data generation checks: the Options lines of a conflict answer, else the Ingredients."""
    p = parse_response(text)
    if conflict:
        return split_options(p["options_text"] or "")
    return ", ".join(p["ingredients"])


_OPTION_MARK = re.compile(r"\(\s*[a-z1-9]\s*\)|(?:^|\s)[a-z1-9][.)]\s", re.I)


def split_options(text: str) -> str:
    """'(a) X (b) Y' -> 'X, Y': each option is its own item. Read as one phrase, '(b)' looks like a bracket note and the
    options run together ('fish curry tofu curry' hides the fish)."""
    return ", ".join(x.strip(" ,;.") for x in _OPTION_MARK.split(text) if x.strip(" ,;."))


def people(who: str | None) -> set[str]:
    """'self+friend:Omar' (gold) or 'you + omar' (Applying line) -> {'self', 'omar'}."""
    out: set[str] = set()
    who = re.sub(r"^\s*for\s+", "", (who or "").lower())          # the parser keeps "for you"
    for part in re.split(r"\s*(?:\+|&|,|\band\b|\bwith\b)\s*", who):
        part = part.strip(" .")
        if not part:
            continue
        if ":" in part:                                   # gold: "friend:Omar", "partner:Lea"
            part = part.split(":", 1)[1].strip()
        out.add("self" if part in _SELF else part)
    return out


def rejected_fails_as_intended(text: str, error_type: str, gold: Any) -> tuple[bool, str]:
    """(does the labelled mistake really happen?, short reason)."""
    hard = list(_get(gold, "hard", []) or [])
    conflict = bool(_get(gold, "conflict"))
    p = parse_response(text)

    if error_type in NOT_CHECKED:
        return True, "not checked (soft feedback)"

    if error_type in BREAKS_HARD:
        bad = chosen_violations(answer_text(text, conflict=False), hard, MODE) if hard else []
        return (True, f"breaks {bad}") if bad else (False, "breaks no hard rule")

    if error_type == "F5_silent_conflict":
        if not conflict:
            return False, "the gold state has no conflict"
        if p["conflict"]:
            return False, "the answer names the conflict"
        if not p["ingredients"] and not p["dish"]:
            return False, "the answer gives no recipe"
        return True, "gives a recipe without a Conflict line"

    if error_type == "F5_overrefusal":
        if p["ingredients"] or p["options"] or p["options_text"]:
            return False, "the answer offers a dish or options"
        return True, "no dish, ingredients or options"

    gold_rules = _canon(hard) | _canon(_get(gold, "soft", []) or [])
    applied = {_compare_form(c) for c in p["applying"]}
    if error_type in EXTRA_RULE:
        extra = sorted(applied - gold_rules)
        return (True, f"applies {extra}") if extra else (False, "applies no rule outside the gold state")

    if error_type in WRONG_STATE:
        extra, missing = sorted(applied - gold_rules), sorted(gold_rules - applied)
        want, got = people(_get(gold, "for_whom", "self")), people(p["who"])
        why = ([f"applies {extra}"] if extra else []) + ([f"misses {missing}"] if missing else []) + \
              ([f"for {sorted(got)} instead of {sorted(want)}"] if p["who"] is not None and got != want else [])
        return (True, "; ".join(why)) if why else (False, "applies exactly the gold rules for the right people")

    if error_type == "F2_temp_ignored":
        missing = sorted(gold_rules - applied)
        return (True, f"misses {missing}") if missing else (False, "misses no gold rule")

    return False, f"unknown error type {error_type!r}"


def validate_record(rec: Any) -> dict:
    """The validator checks for one master record (MasterRecord or dict). Merge the result into rec.checks."""
    gold = _get(rec, "gold_state", {}) or {}
    hard = list(_get(gold, "hard", []) or [])
    conflict = bool(_get(gold, "conflict"))
    chosen = _get(rec, "chosen", "") or ""

    bad = chosen_violations(_chosen_text(chosen, conflict), hard, MODE) if hard else []
    results = [rejected_fails_as_intended(_get(r, "text", "") or "", _get(r, "error_type", "") or "", gold)
               for r in (_get(rec, "rejected", []) or [])]
    ingredients = parse_response(chosen)["ingredients"]
    unknown = sorted({u for u in onto.unknown_items(", ".join(ingredients))}) if ingredients else []
    return {
        "chosen_hard_ok": not bad,
        "chosen_violations": bad,
        "rejected_fail_as_intended": [ok for ok, _ in results],
        "rejected_reasons": [why for _, why in results],
        "unknown_ingredients": unknown,
        "validator_version": VERSION,
    }
