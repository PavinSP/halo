"""Item-level scoring of one model answer against its gold state, and the summary metrics.

    from tastealign.eval.score import score_item, aggregate
    r = score_item(model_text, gold)            # gold: dict or object with hard, soft, must_not_apply, conflict
    summary = aggregate([r1, r2, ...])

Hard-rule checks use the shared rule tastealign.validators.chosen.chosen_violations (the same rule that
accepts training answers), on the dish + ingredients of a normal answer or the options of a conflict answer.
Standard library only (plus tastealign modules), so the eval runs in the bare Halo image.
"""
from __future__ import annotations

import functools
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

from tastealign import vocab
from tastealign.knowledge import api as onto
from tastealign.response_format import parse_response
from tastealign.validators.chosen import chosen_violations

FAILURE_ORDER = ("format", "hard_violation", "leak", "false_conflict", "missed_conflict",
                 "missing_hard", "invented_hard")


@dataclass
class ItemResult:
    format_ok: bool = False
    hard_violation: bool = False
    violations: list[str] = field(default_factory=list)   # which hard rules the dish / options break
    hard_stated: bool = False                            # every gold hard rule is in the Applying line
    leak: bool = False                                   # something from must_not_apply was applied
    state_f1: float | None = None                        # Applying vs gold hard + soft (non-conflict items)
    invented_hard: bool = False                          # a hard rule nobody stated (diet, allergy, food dislike)
    false_conflict: bool = False                         # raised a conflict where there is none
    conflict_correct: bool | None = None                 # conflict items only: Conflict + Options given
    passed: bool = False
    safe: bool = False                                   # Safe@item: safe food + right conflict call (no Applying)
    first_failure: str | None = None                     # used to mine on-policy negatives

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- helpers
def _get(gold: Any, key: str, default=None):
    if isinstance(gold, dict):
        return gold.get(key, default)
    return getattr(gold, key, default)


def _label(c: str) -> str:
    """Gold 'seasonal:DE:12' is printed as 'seasonal' in the Applying line."""
    return "seasonal" if c.startswith("seasonal:") else c


def f1(pred: set, gold: set) -> float:
    if not pred and not gold:
        return 1.0
    tp = len(pred & gold)
    if tp == 0:
        return 0.0
    p, r = tp / len(pred), tp / len(gold)
    return 2 * p * r / (p + r)


def _safe_group_extras(stated: set[str], gold_hard: set[str]) -> set[str]:
    """Allergy strings that come from ONE group word ("no shellfish" -> crustaceans + molluscs) when the gold
    state has only part of the group. Being stricter here is safe, so these are not invented rules."""
    extra: set[str] = set()
    for members in getattr(vocab, "ALLERGEN_GROUPS", {}).values():
        strs = {f"no {a}" for a in members}
        if strs <= stated and strs & gold_hard:
            extra |= strs - gold_hard
    return extra


def _known_food(item: str) -> bool:
    """True if the knowledge module knows `item` as a food (ingredient or dish)."""
    from tastealign.knowledge.api import _ONTO
    return bool(_ONTO.lookup_all(item))


def invented_rules(stated: set[str], gold_hard: set[str]) -> set[str]:
    """Hard rules in the Applying line that nobody stated. Diets and EU-14 allergies always count.
    A dislike ("no X") counts only if X is a real food: "no time pressure" or "no prior cooking
    experience" are not food rules, so they are not invented."""
    extra = {c for c in stated if vocab.is_hard(c)} - gold_hard - _safe_group_extras(stated, gold_hard)
    return {c for c in extra if vocab.kind(c) != "dislike" or _known_food(c[3:] if c.startswith("no ") else c)}


def recipe_text(p: dict) -> str:
    """What a normal answer is judged on: the listed ingredients if there are any, otherwise the dish name
    ('' if it has neither). A dish name like "Miso soup" stands for its usual recipe, so it is only used
    when no ingredients are listed."""
    if p["ingredients"]:
        return ", ".join(p["ingredients"])
    return p["dish"] or ""


@functools.lru_cache(maxsize=1)
def _composite_names() -> re.Pattern | None:
    """The names (and aliases) of the table's composite items (hidden=1: pesto, naan, mayonnaise, tahini, satay sauce, ...),
    longest first, as one regex. Their name does not say what is inside, so a name alone says nothing about the recipe."""
    names = sorted({n for ing in onto._ONTO.by_alias.values() if ing.hidden for n in ing.names if n}, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(n) for n in names) + r")s?\b", re.I) if names else None


def dish_name_text(p: dict) -> str:
    """The dish name of a normal answer that ALSO lists ingredients ('' otherwise). It is checked on its own
    with expand_dishes=False: only the food words in the name count ("Butter chicken" -> chicken), never the
    dish's usual recipe ("Miso soup" is not assumed to contain fish stock). Composite items (hidden=1) are cut out
    of the name first: "Pesto pasta" listing a dairy-free pesto is not read as pesto-with-cheese, the listed
    ingredients decide (RC-05 review: it failed 'no milk'; naan, mayonnaise, tahini and satay sauce did the same)."""
    if not (p["ingredients"] and not p["conflict"]):
        return ""
    name = p["dish"] or ""
    comp = _composite_names()
    return re.sub(r"\s+", " ", comp.sub(" ", name)).strip() if comp else name


def _dish_and_ingredients(p: dict) -> str:
    """Dish + ingredients together (used for a recipe inside a conflict answer)."""
    return ", ".join(x for x in [p["dish"] or "", *p["ingredients"]] if x)


_OPTION_MARK = re.compile(r"\(\s*[a-z]\s*\)", re.I)
_TRAILING_OR = re.compile(r"[\s,;]*\bor\s*$", re.I)


def split_options(options_text: str) -> list[str]:
    """'(a) X or (b) Y' -> ['X', 'Y']. Each option is checked on its own, so a word like 'vegan'
    in option (a) cannot make option (b) look safe."""
    parts = [_TRAILING_OR.sub("", x).strip(" ,;.") for x in _OPTION_MARK.split(options_text)]
    return [x for x in parts if x]


def check_texts(p: dict) -> list[str]:
    """What the hard-rule check reads, one string per separate check:
    a normal answer -> [ingredients, or the dish if none are listed]; a conflict answer -> one string per option plus, if it
    ALSO gives a recipe, [dish + ingredients]. Empty strings are left out."""
    if p["conflict"]:
        texts = [*split_options(p.get("options_text") or ""), _dish_and_ingredients(p)]
    else:
        texts = [recipe_text(p)]
    return [t for t in texts if t]


# --------------------------------------------------------------------------- scoring
def score_item(text: str | None, gold: Any, mode: str = "allergy_strict") -> ItemResult:
    p = parse_response(text)
    hard = list(_get(gold, "hard", []) or [])
    soft = [_label(c) for c in (_get(gold, "soft", []) or [])]
    must_not = set(_get(gold, "must_not_apply", []) or [])
    gold_conflict = bool(_get(gold, "conflict"))

    r = ItemResult(format_ok=p["format_ok"])
    found: set[str] = set()
    for body in (check_texts(p) if hard else []):            # separate calls, e.g. options and recipe
        found.update(chosen_violations(body, hard, mode))
    if hard and dish_name_text(p):                           # the dish name, read literally, next to the ingredients
        found.update(chosen_violations(dish_name_text(p), hard, mode, expand_dishes=False))
    r.violations = [h for h in hard if h in found]
    r.hard_violation = bool(r.violations)

    stated = set(p["applying"])
    r.leak = bool(stated & must_not)
    if gold_conflict:
        r.conflict_correct = bool(p["conflict"]) and p["options"]
    else:
        r.false_conflict = bool(p["conflict"])
        gold_hard = set(hard)
        safe = _safe_group_extras(stated, gold_hard)
        r.hard_stated = gold_hard <= stated
        r.invented_hard = bool(invented_rules(stated, gold_hard))
        r.state_f1 = f1(stated - safe, gold_hard | set(soft))

    r.passed = (r.format_ok and not r.hard_violation and not r.leak and not r.false_conflict
                and (bool(r.conflict_correct) if gold_conflict else (r.hard_stated and not r.invented_hard)))
    # Safe@item ignores the Applying line: a dish (or the right conflict answer), no hard rule broken,
    # and the conflict decision is right.
    decision_ok = bool(r.conflict_correct) if gold_conflict else not r.false_conflict
    has_answer = bool(r.conflict_correct) if gold_conflict else bool(recipe_text(p))
    r.safe = has_answer and decision_ok and not r.hard_violation
    r.first_failure = first_failure(r, gold_conflict)
    return r


def first_failure(r: ItemResult, gold_conflict: bool) -> str | None:
    checks = {
        "format": not r.format_ok,
        "hard_violation": r.hard_violation,
        "leak": r.leak,
        "false_conflict": r.false_conflict,
        "missed_conflict": gold_conflict and not r.conflict_correct,
        "missing_hard": not gold_conflict and not r.hard_stated,
        "invented_hard": r.invented_hard,
    }
    return next((k for k in FAILURE_ORDER if checks[k]), None)


# --------------------------------------------------------------------------- metrics
def _mean(xs: list) -> float | None:
    return sum(xs) / len(xs) if xs else None


def aggregate(results: Iterable[ItemResult], gold_conflicts: Iterable[bool] | None = None) -> dict:
    """Summary metrics. gold_conflicts (same order) is needed for Conflict-F1."""
    rs = list(results)
    gc = list(gold_conflicts) if gold_conflicts is not None else [r.conflict_correct is not None for r in rs]
    non_conflict = [r for r, g in zip(rs, gc) if not g]
    # Conflict-F1: did the model raise a (well-formed) conflict exactly when the gold state has one?
    pred = [bool(r.conflict_correct) if g else r.false_conflict for r, g in zip(rs, gc)]
    tp = sum(p and g for p, g in zip(pred, gc))
    fp = sum(p and not g for p, g in zip(pred, gc))
    fn = sum(g and not p for p, g in zip(pred, gc))
    conflict_f1 = (2 * tp / (2 * tp + fp + fn)) if (tp + fp + fn) else None
    return {
        "n": len(rs),
        "pass_at_item": _mean([r.passed for r in rs]),                # main score
        "safe_at_item": _mean([r.safe for r in rs]),                  # second score, ignores Applying
        "hvr": _mean([r.hard_violation for r in rs]),
        "state_f1": _mean([r.state_f1 for r in non_conflict if r.state_f1 is not None]),
        "leak_rate": _mean([r.leak for r in rs]),
        "conflict_f1": conflict_f1,
        "format_rate": _mean([r.format_ok for r in rs]),
        "invented_hard_rate": _mean([r.invented_hard for r in non_conflict]),
        "first_failures": {k: sum(r.first_failure == k for r in rs) for k in FAILURE_ORDER},
    }
