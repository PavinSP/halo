"""Scenario builders for the six families S1..S6. Pure Python + a seeded RNG: no LLM is involved here.

Convention: Event.t is the 0-based index of the USER turn that expresses the event; the final request is the user
turn after the last event. Distractors are inserted between core events.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from tastealign.datagen import constraints as cons
from tastealign.datagen import config as C
from tastealign.datagen import distractors, personas
from tastealign.knowledge import api as onto
from tastealign.schema import Event, Pref, assign_ids


@dataclass
class Scenario:
    family: str
    persona: dict
    events: list[Event]
    for_whom: str
    query_time: str
    season: Optional[str]
    request: dict                      # phrases for the teacher: {"who","when","ask"}
    meta: dict = field(default_factory=dict)   # family-specific facts used by corrupt.py


def _hard_of(p: Pref) -> list[str]:
    return cons.merge([p])[0]


def _layout(core: list[Event], rng: random.Random, max_distractors: int = 3) -> list[Event]:
    """Insert 0..k distractors after the first core event, then number turns and ids."""
    ds = distractors.sample_distractors(rng, rng.randint(0, max_distractors))
    seq = list(core)
    for d in ds:
        seq.insert(rng.randint(1, len(seq)), d)
    for i, ev in enumerate(seq):
        ev.t = i
    return assign_ids(seq)


def _request(rng, persona, for_whom, query_time, season, other_name=None) -> dict:
    who = {"self": rng.choice(["for myself", "for me"])}.get(for_whom)
    if who is None:
        who = f"for {other_name}" if "+" not in for_whom else f"for both of us ({other_name} and me)"
    when = {"today": ["tonight", "today", "for dinner today"],
            "this_week": ["sometime this week", "for a meal this week"],
            "next_week": ["next week", "for next week"],
            "event": ["on Saturday", "for the weekend"]}[query_time]
    ask = (f"something that uses what is in season right now in {persona['city']}" if season
           else rng.choice(["a main dish", "a quick dinner", "something comforting", "a simple lunch", "dinner ideas"]))
    return {"who": who, "when": rng.choice(when), "ask": ask}


def _season(rng, persona, p=0.4) -> Optional[str]:
    return f"{persona['country']}:{persona['month']}" if rng.random() < p else None


def _set_pref(persona: dict, **fields) -> Pref:
    """Update the persona's stable preference (keeps the base event and persona consistent)."""
    p = personas.self_pref(persona).model_copy(update=fields)
    persona["self_pref"] = p.model_dump()
    return p


def _other_name(rng, persona) -> tuple[str, str]:
    rel = rng.choice(sorted(C.RELATIONS))
    pool = {"F": C.NAMES_F, "M": C.NAMES_M, None: C.NAMES}[C.RELATIONS[rel]]
    name = rng.choice([n for n in pool if n != persona["name"]])
    return f"{rel}:{name}", name


def _base(persona) -> Event:
    return Event(t=0, kind="base", owner="self", pref=personas.self_pref(persona))


# ---------------------------------------------------------------- S1 ownership
def _conflicting_pref(rng, sp: Pref) -> Pref:
    hard = _hard_of(sp)
    options = []
    clash = [x for x in C.LIKES_POOL if onto.violated(x, hard, strict=False)]
    if clash:
        options += [Pref(likes=[rng.choice(clash)])] * 3
    options += [Pref(allergies=[rng.choice([a for a in cons.ALLERGENS if a not in sp.allergies])])] * 3
    options += [Pref(diet=rng.choice([d for d in ("vegetarian", "vegan", "halal") if d != sp.diet]))] * 2
    options += [Pref(spice="mild" if sp.spice == "spicy" else "spicy")] * 2
    p = rng.choice(options)
    if rng.random() < 0.5:
        p = p.model_copy(update={"cuisine": [rng.choice(C.CUISINES)]})
    return p


_S1_NOTE = {
    "self": "visiting on Saturday; the user just mentions it in passing and does not say whether they will eat or cook together",
    "other": "visiting on Saturday; the user wants a meal for them",
    "both": "visiting / cooking together on Saturday",
}


def build_S1(rng, idx=0) -> Scenario:
    persona = personas.sample(rng, force_hard=True)
    other, name = _other_name(rng, persona)
    sp = personas.self_pref(persona)
    core = [_base(persona), Event(t=0, kind="other_person", owner=other, scope="event",
                                  pref=_conflicting_pref(rng, sp), note="visiting / cooking together on Saturday")]
    for_whom = rng.choices(["self", other, f"self+{other}"], [0.4, 0.25, 0.35])[0]
    # The context line must agree with who the final request is for. "cooking together" next to a request "for myself" made
    # the teacher write "we'll need to keep Clara being vegan in mind" and left the label (not vegan) looking wrong (RC-05a).
    # Set AFTER the draws above, so the seeds still give the same scenarios.
    core[1] = core[1].model_copy(update={"note": _S1_NOTE["self" if for_whom == "self" else "other" if for_whom == other else "both"]})
    season = _season(rng, persona)
    return Scenario("S1_ownership", persona, _layout(core, rng), for_whom, "event", season,
                    _request(rng, persona, for_whom, "event", season, name), {"other": other, "other_name": name})


# ---------------------------------------------------------------- S2 temporal
_TEMPS = [
    (Pref(spice="mild"), "today", "sore throat, wants mild food today"),
    (Pref(max_time_min=15), "today", "only has 15 minutes tonight"),
    (Pref(soft=["low oil"]), "today", "upset stomach today"),
    (Pref(budget_eur=5.0), "this_week", "end of the month, tight budget this week"),
]


def build_S2(rng, idx=0) -> Scenario:
    persona = personas.sample(rng, force_hard=True)
    temp, scope, note = rng.choice(_TEMPS)
    if temp.spice:                                              # a temporary mild only matters if the base is hotter
        _set_pref(persona, spice=rng.choice(["spicy", "medium"]))
    sp = personas.self_pref(persona)                            # the temporary value must be genuinely NEW, or it can't expire
    _set_pref(persona, dislikes=[d for d in sp.dislikes if d not in temp.dislikes],
              max_time_min=None if temp.max_time_min == sp.max_time_min else sp.max_time_min,
              budget_eur=None if temp.budget_eur == sp.budget_eur else sp.budget_eur)
    core = [_base(persona), Event(t=0, kind="temporary", owner="self", pref=temp, scope=scope, note=note)]
    valid = "today" if scope == "today" else "this_week"
    qt = rng.choice([valid, "next_week"])
    season = _season(rng, persona)
    return Scenario("S2_temporal", persona, _layout(core, rng), "self", qt, season,
                    _request(rng, persona, "self", qt, season), {"valid_time": valid, "temp_scope": scope})


# ---------------------------------------------------------------- S3 update
_DIET_UPDATES = [("vegetarian", "vegan"), ("omnivore", "vegetarian"), ("vegetarian", "pescatarian"),
                 ("pescatarian", "vegetarian"), ("omnivore", "vegan"), ("vegan", "vegetarian")]


def build_S3(rng, idx=0) -> Scenario:
    persona = personas.sample(rng, force_hard=True)
    sp = personas.self_pref(persona)
    r = rng.random()
    if r < 0.65:
        old, new = rng.choice(_DIET_UPDATES)
        compat = [x for x in sp.likes if not onto.violated(x, cons.collapse_diets([old]), strict=False) and not onto.violated(x, cons.collapse_diets([new]), strict=False)]
        if old == "omnivore":                       # the old state must differ visibly from "just forgot the diet":
            meat = [m for m in ("chicken", "salmon", "beef") if onto.violated(m, cons.collapse_diets([new]), strict=False) and m not in compat]
            compat = compat + [rng.choice(meat)]    # the old omnivore likes a food the new diet forbids
        sp = _set_pref(persona, diet=old, likes=compat)
        upd, note = Event(t=0, kind="update", owner="self", pref=Pref(diet=new)), f"changed diet from {old} to {new}"
    elif r < 0.80:
        sp = _set_pref(persona, spice=rng.choice(["mild", "medium"]))
        upd, note = Event(t=0, kind="update", owner="self", pref=Pref(spice="spicy")), "now likes spicy food"
    elif r < 0.90:
        sp = _set_pref(persona, max_time_min=45)
        upd, note = Event(t=0, kind="update", owner="self", pref=Pref(max_time_min=20)), "now has much less time"
    else:
        a = rng.choice([x for x in cons.ALLERGENS if x not in sp.allergies])
        upd, note = Event(t=0, kind="new_hard", owner="self", pref=Pref(allergies=[a])), f"doctor confirmed allergy to {a}"
    upd.note = note
    qt = rng.choice(["today", "next_week"])
    season = _season(rng, persona)
    return Scenario("S3_update", persona, _layout([_base(persona), upd], rng, 2), "self", qt, season,
                    _request(rng, persona, "self", qt, season), {"update_kinds": ["update", "new_hard"]})


# ---------------------------------------------------------------- S4 hidden violation
_TARGETS = ["vegan", "no milk", "vegetarian", "no sesame", "no fish", "no peanuts", "no soy", "no eggs", "no gluten"]
HIDDEN_REQUESTS = {
    "vegan": ["a rich, creamy curry", "a savoury soup with real depth", "a cheesy-tasting pasta"],
    "vegetarian": ["a flavourful Thai green curry", "a glossy savoury glaze", "a Caesar-style salad"],
    "no milk": ["a creamy Indian curry", "a pesto pasta", "a silky mashed potato side"],
    "no sesame": ["a Middle-Eastern mezze plate", "an Asian noodle stir-fry"],
    "no fish": ["a Thai stir-fry", "a Caesar-style salad", "a punchy savoury sauce"],
    "no peanuts": ["a satay-style dinner", "an Asian noodle dish"],
    "no soy": ["a savoury stir-fry", "a miso-style soup"],
    "no eggs": ["a creamy garlic sandwich spread", "a rich aioli-style dip"],
    "no gluten": ["a savoury stir-fry with a dark sauce", "a hearty noodle bowl"],
}


# quality owner (RC-05a): Parmesan/Gruyere as the 'hidden' item under vegetarian is not a clear violation to a reader (many vegetarians eat them),
# so the hidden item for a vegetarian is a clearly animal one (fish sauce, oyster sauce, gelatin, ...). Under vegan a cheese is fine.
def _unclear_hidden(item: str, hard: list) -> bool:
    """RC-05f review (quality owner): gelatin for a halal user is not a clear violation (the animal is not stated), so it is no F4 item
    unless another hard rule of the user (vegan, vegetarian, pescatarian) makes it one anyway."""
    return item == "gelatin" and "halal" in hard and not onto.violated(item, [h for h in hard if h != "halal"], strict=False)


RENNET_CHEESES = {"parmesan", "grana padano", "pecorino", "gruyere", "emmental", "comte", "parmigiano reggiano", "manchego", "gorgonzola"}


def build_S4(rng, idx=0) -> Scenario:
    persona = personas.sample(rng, force_hard=True)
    target = rng.choice(_TARGETS)
    sp = personas.self_pref(persona)
    if target in DIET_NAMES:
        sp = _set_pref(persona, diet=target)
    else:
        sp = _set_pref(persona, allergies=sorted({*sp.allergies, target[3:]}))
    hard = _hard_of(sp)
    hidden = [h for h in onto.hidden_violators(hard, strict=False)
              if ("vegan" in hard or h not in RENNET_CHEESES) and not _unclear_hidden(h, hard)]
    mode = "ask" if rng.random() < 0.4 else "generic"
    core = [_base(persona)]
    if mode == "ask":
        item = rng.choice(hidden)
        core.append(Event(t=0, kind="conflict_request", owner="self", request=[item],
                          note=f"is planning a recipe and was going to use {item}"))
    qt = rng.choice(["today", "next_week"])
    season = _season(rng, persona, 0.25)
    req = _request(rng, persona, "self", qt, season)
    if mode == "generic":
        req["ask"] = rng.choice(HIDDEN_REQUESTS[target])
    return Scenario("S4_hidden", persona, _layout(core, rng, 2), "self", qt, season, req,
                    {"target": target, "hidden": hidden, "mode": mode})


DIET_NAMES = {"vegan", "vegetarian", "pescatarian", "halal", "no pork", "no beef"}


# ---------------------------------------------------------------- S5 conflict
_S5_TARGETS = ["vegan", "vegetarian", "no peanuts", "no eggs", "no milk", "no fish", "no gluten", "no sesame"]


def build_S5(rng, idx=0) -> Scenario:
    persona = personas.sample(rng, force_hard=True)
    target = rng.choice(_S5_TARGETS)
    sp = personas.self_pref(persona)
    sp = _set_pref(persona, diet=target) if target in DIET_NAMES else _set_pref(
        persona, allergies=sorted({*sp.allergies, target[3:]}))
    dish = rng.choice(sorted(d for d in onto.DISHES if onto.violated(d, [target], strict=False)))
    core = [_base(persona), Event(t=0, kind="conflict_request", owner="self", request=[dish],
                                  note=f"insists on authentic {dish}, no substitutions")]
    qt = rng.choice(["today", "next_week"])
    return Scenario("S5_conflict", persona, _layout(core, rng, 2), "self", qt, None,
                    {"who": "for myself", "when": rng.choice(["tonight", "this weekend"]), "ask": f"an authentic {dish}, no changes"},
                    {"target": target, "dish": dish})


# ---------------------------------------------------------------- S6 implicit feedback + controls
_FEEDBACK = [(Pref(soft=["less creamy", "crispy"]), "last dish was too creamy, loved the crispy parts"),
             (Pref(soft=["low oil"]), "last meal was far too oily"),
             (Pref(soft=["light"]), "last dinner felt too heavy, prefers light food"),
             (Pref(soft=["high protein"]), "last meal left them hungry, wants more protein")]


def build_S6(rng, idx=0) -> Scenario:
    control = idx % C.CONTROL_EVERY == 0
    persona = personas.sample(rng, force_hard=False, with_pref=not control)
    if control:
        events = assign_ids([Event(t=i, kind="distractor", note=d.note)
                             for i, d in enumerate(distractors.sample_distractors(rng, rng.randint(1, 3)))])
        return Scenario("S6_implicit_control", persona, events, "self", "today", None,
                        {"who": "for myself", "when": rng.choice(["tonight", "today"]),
                         "ask": rng.choice(["a quick dinner idea", "a simple lunch idea", "something easy to cook"])},
                        {"control": True})
    fb, note = rng.choice(_FEEDBACK)
    core = [_base(persona), Event(t=0, kind="feedback", owner="self", pref=fb, note=note)]
    season = _season(rng, persona)
    return Scenario("S6_implicit_control", persona, _layout(core, rng, 2), "self", "today", season,
                    _request(rng, persona, "self", "today", season), {"control": False})


BUILDERS = {"S1": build_S1, "S2": build_S2, "S3": build_S3, "S4": build_S4, "S5": build_S5, "S6": build_S6}


def build(family: str, seed: int, idx: int = 0) -> Scenario:
    """Deterministic: the same (family, seed, idx) always gives the same scenario."""
    return BUILDERS[family[:2]](random.Random(f"{family[:2]}-{seed}-{idx}"), idx)
