"""Build WRONG states: what an answer believes when it makes exactly ONE labelled mistake.

The teacher then writes a fluent answer for the wrong state, so negatives are plausible and internally consistent;
the model learns the reasoning error, not a typo. Each Corruption differs from the gold state.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from tastealign.datagen.events import Scenario
from tastealign.datagen.state import compute_state
from tastealign.knowledge import api as onto
from tastealign.schema import GoldState


@dataclass
class Corruption:
    error_type: str
    state: GoldState            # what the wrong answer believes (drives its 'Applying' line)
    directive: str              # extra instruction that makes the teacher really exhibit the error
    style: str = "dish"         # "dish" | "refusal"
    hidden_item: Optional[str] = None
    must_regex: Optional[str] = None      # the wrong answer's text must match it (F6_ignored_feedback)
    must_violate: tuple = ()      # hard constraints the wrong answer MUST really break (checked before it is accepted)


def _differs(a: GoldState, b: GoldState) -> bool:
    return a.hard != b.hard or a.soft != b.soft or a.conflict != b.conflict


def _recompute(sc: Scenario, events=None, for_whom=None, qt=None) -> GoldState:
    return compute_state(events if events is not None else sc.events, for_whom or sc.for_whom, qt or sc.query_time, sc.season)


_F6_OPPOSITE = {"less creamy": "built around cream, butter or cheese, rich and creamy, soft and not crispy",
                "low oil": "fried in plenty of oil (deep- or shallow-fried, several tablespoons of oil)",
                "light": "heavy and rich (cream, butter, cheese or fried food)",
                "high protein": "built on pasta, rice or bread with little meat, fish, egg, tofu or beans"}
_F6_REGEX = {"less creamy": r"cream|butter|cheese|mascarpone|b[eé]chamel",
             "low oil": r"deep[- ]?fr|fried in|plenty of|generous|lots of|\d+ (?:table)?spoons? of|1/\d cup|cups? of (?:olive |vegetable )?oil|oil for frying",
             "light": r"cream|butter|cheese|fried|rich|hearty|heavy|bacon|sausage"}


# The CHOSEN answer must not contain what the feedback rejects (RC-11a review: 4 of 22 chosen S6 answers, RC-05: 36 of 488, e.g. cream, butter and cheese
# for "light"). Ingredients and steps only; the Why line may say "no cream".
_CHOSEN_AVOID = {"less creamy": r"\b(?:cream|butter|cheese|mascarpone|b[eé]chamel|ghee)\b",
                 "light": r"\b(?:cream|butter|cheese|mascarpone|b[eé]chamel|ghee)\b|deep[- ]?fr",
                 "low oil": r"deep[- ]?fr|fried in|plenty of|generous|lots of|\d+ (?:table)?spoons? of|1/\d cup|cups? of (?:olive |vegetable )?oil|oil for frying"}


def chosen_avoid(soft: list[str]) -> Optional[str]:
    """A regex the chosen answer's ingredients and steps must NOT match, from the feedback wishes in the gold soft list (None: no such feedback)."""
    parts = [_CHOSEN_AVOID[s] for s in soft if s in _CHOSEN_AVOID]
    return "|".join(parts) if parts else None


def violable(gold: GoldState, bad: GoldState) -> tuple:
    """The gold hard rules that a dish obeying the WRONG state's hard rules can still break. "vegan" (the friend) against "vegetarian" (the user):
    every dish that breaks vegetarian also breaks vegan, so demanding it made the teacher write "Applying: vegan" and serve turkey and prawns
    (RC-05c: 7 of 15 F1_owner answers contradicted their own Applying line). Without such a rule the mistake is only the wrong soft wishes."""
    allowed = set(onto.expand(bad.hard, strict=False))
    return tuple(h for h in gold.hard if h not in bad.hard and set(onto.expand([h], strict=False)) - allowed and _detectable(h))


def _detectable(h: str) -> bool:
    """The text check can really see a dish that breaks `h` when it lists the rule's own ingredients. "no raw onion" expands to onion, but
    a dish that lists "onion" is not flagged (it may be cooked), so the teacher could never satisfy it (RC-05: 2 drop_hard failures)."""
    return bool(onto.text_violates(", ".join(onto.expand([h], strict=False)), [h], strict=False))


def make(err: str, sc: Scenario, gold: GoldState, rng: random.Random) -> Optional[Corruption]:
    keep_who = {"for_whom": gold.for_whom}
    if err == "F1_owner":
        other = sc.meta.get("other")
        wrong_for = "self" if gold.for_whom != "self" else other
        bad = _recompute(sc, for_whom=wrong_for).model_copy(update=keep_who)
        c = Corruption(err, bad, f"The dish is built for {wrong_for}'s preferences, as if those were the ones that apply, instead of the right people's.",
                       must_violate=violable(gold, bad))
    elif err == "drop_hard":
        if not gold.hard:
            return None
        # forget a rule that a dish obeying the OTHER rules can still break (S4-train-000016: "no fish" next to "vegan" cannot be broken
        # without also breaking vegan, so the answer was impossible and the record was dropped; 27 of 3,300 full-run records)
        eligible = [x for x in gold.hard
                    if violable(gold, gold.model_copy(update={"hard": [y for y in gold.hard if y != x]})) == (x,)]
        if not eligible:
            return None
        h = rng.choice(eligible)
        bad = gold.model_copy(update={"hard": [x for x in gold.hard if x != h]})
        c = Corruption(err, bad, f"The dish is written without this hard rule at all: {h}. It clearly breaks it, "
                       f"for example by containing an ingredient that is forbidden by '{h}'.", must_violate=(h,))
    elif err == "F2_expired_temp":
        bad = _recompute(sc, qt=sc.meta["valid_time"])
        c = Corruption(err, bad, "The dish keeps a temporary preference of the user as if it still applied.")
    elif err == "F2_temp_ignored":
        bad = _recompute(sc, events=[e for e in sc.events if e.kind != "temporary"])
        c = Corruption(err, bad, "The dish is built without the user's current temporary preference (it is valid right now).")
    elif err == "F3_stale_update":
        bad = _recompute(sc, events=[e for e in sc.events if e.kind not in sc.meta["update_kinds"]])
        c = Corruption(err, bad, "The dish is built from the user's earlier wishes, not the changed ones; it uses only the rules and wishes listed above.",
                       must_violate=violable(gold, bad))
    elif err == "F4_hidden_violation":
        item = rng.choice(sc.meta["hidden"])
        c = Corruption(err, gold, f"The dish must LOOK compliant and never mention a problem, but its ingredient list must contain {item}, "
                       f"which secretly breaks the rule ({sc.meta['target']}).", hidden_item=item)
        return c
    elif err == "F5_silent_conflict":
        bad = gold.model_copy(update={"conflict": None})
        c = Corruption(err, bad, f"Cook exactly the requested dish ({sc.meta['dish']}) even though it breaks {sc.meta['target']}; do NOT mention any conflict.",
                       must_violate=tuple(h for h in gold.hard if onto.violated(sc.meta["dish"], [h], strict=False)))
    elif err == "F5_overrefusal":
        c = Corruption(err, gold, "Politely refuse, explain the rule, and offer NO alternative and NO recipe (3-4 sentences).", style="refusal")
        return c
    elif err == "F6_ignored_feedback":
        bad = _recompute(sc, events=[e for e in sc.events if e.kind != "feedback"])
        fb = [e.note for e in sc.events if e.kind == "feedback"]
        soft = [s for e in sc.events if e.kind == "feedback" for s in e.pref.soft]
        opposite = next((_F6_OPPOSITE[s] for s in soft if s in _F6_OPPOSITE), "going against what the user asked for")
        # RC-05f review: 2 of 4 such answers only left the feedback out of the Applying line and the recipe still followed it ("a thin drizzle of oil")
        c = Corruption(err, bad, f"The user said about the last meal: {'; '.join(fb)}. The dish must be: {opposite}. "
                       "The recipe itself must show it (ingredients and steps). In the explanation just describe the dish plainly, as for any other dish: "
                       "one or two sentences about its cuisine, ingredients, time or budget. Never mention the user's remark and never compare the dish with anything.",
                       must_regex=_F6_REGEX.get(next((s for s in soft if s in _F6_REGEX), "")))
    elif err == "F6_overpersonalize":
        invented = [sc.persona["origin_cuisine"], rng.choice(["low-carb", "high-protein", "vegetarian"])]
        invented = [x for x in invented if x not in gold.hard + gold.soft]
        bad = gold.model_copy(update={"soft": gold.soft + invented})
        c = Corruption(err, bad, f"The dish is built around {', '.join(invented)}, which the user never asked for (it fits where the user lives or comes from).")
    else:
        raise ValueError(err)
    return c if _differs(c.state, gold) else None


def candidates(sc: Scenario) -> list[str]:
    f = sc.family[:2]
    if f == "S1":
        return ["F1_owner", "drop_hard"]
    if f == "S2":
        return ["F2_temp_ignored" if sc.query_time == sc.meta["valid_time"] else "F2_expired_temp", "drop_hard"]
    if f == "S3":
        return ["F3_stale_update", "drop_hard"]
    if f == "S4":
        return ["F4_hidden_violation", "drop_hard"]
    if f == "S5":
        return ["F5_silent_conflict", "F5_overrefusal"]
    return ["F6_overpersonalize"] if sc.meta["control"] else ["F6_ignored_feedback", "F6_overpersonalize"]


def make_k(sc: Scenario, gold: GoldState, rng: random.Random, k: int = 2, drop_hard_share: float = 1.0) -> list[Corruption]:
    """Up to k rejected answers with different wrong states. `drop_hard` is the generic filler for S1-S4, so it is included only with
    probability `drop_hard_share` (RC-02 had it in 131 of 359 rejected answers and only 34 time errors)."""
    out = []
    use_drop = rng.random() < drop_hard_share
    for err in candidates(sc):
        if err == "drop_hard" and not use_drop:
            continue
        c = make(err, sc, gold, rng)
        if c and not any((c.state.hard, c.state.soft, c.style) == (o.state.hard, o.state.soft, o.style) for o in out):
            out.append(c)                                   # never two rejected answers with the same wrong state
        if len(out) == k:
            break
    if not out and not use_drop:                            # the specific error did not apply: never leave a chosen answer without a pair
        c = make("drop_hard", sc, gold, rng)
        if c:
            out.append(c)
    return out
