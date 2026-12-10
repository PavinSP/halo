"""The preference-state engine: from a list of conversation events to the CORRECT constraints (GoldState).

This is the heart of the data. An LLM never decides what is correct; this file does, with six rules:

  R1 ownership   Events whose owner is not part of the meal never enter the state. For a group meal
                 ('self+friend:Arjun') the hard constraints of everyone are UNIONED.
  R2 scope       'today'/'this_week'/'event' preferences apply only when the final request is about that time.
                 'expired' never applies. 'permanent' always applies.
  R3 latest wins A later value for the same single-valued attribute (diet, spice, time, budget) replaces the earlier
                 one. Allergies, likes, dislikes, cuisines accumulate. The replaced value goes to must_not_apply.
  R4 hard > soft Allergies/diet are never traded off. A soft wish that a hard rule forbids is dropped ('relaxed').
  R5 conflict    If the user REQUESTS something that breaks a hard rule, `conflict` is set: the right answer flags
                 it and offers alternatives instead of silently complying or refusing.
  R6 inference   Feedback ('too creamy') creates only SOFT preferences. It can never create a diet or an allergy.

Pure Python, deterministic, no LLM, no randomness.
"""
from __future__ import annotations

from typing import Optional

from tastealign.datagen import constraints as cons
from tastealign.knowledge import api as onto
from tastealign.schema import Event, GoldState, Pref, QueryTime, Scope

SCALAR_FIELDS = ("diet", "spice", "max_time_min", "budget_eur")        # single-valued: latest wins (R3)
LIST_FIELDS = ("allergies", "likes", "dislikes", "cuisine", "soft")            # accumulate (R3)


def scope_active(scope: Scope, query_time: QueryTime) -> bool:
    """R2: is a preference with this scope valid at the time of the final request?"""
    if scope == "permanent":
        return True
    if scope == "expired":
        return False
    if scope == "today":
        return query_time == "today"
    if scope == "this_week":
        return query_time in ("today", "this_week")
    if scope == "event":
        return query_time == "event"
    raise ValueError(scope)


def applies(ev: Event, for_whom: str, query_time: QueryTime) -> bool:
    """R1 + R2: does this event count for this meal and this time?"""
    return ev.owner in for_whom.split("+") and scope_active(ev.scope, query_time)


def soft_only(p: Pref) -> Pref:
    """R6: feedback may never create a hard rule (diet, allergy or, in the contract, a dislike)."""
    return p.model_copy(update={"diet": None, "allergies": [], "dislikes": []})


def merge_latest_wins(base: Pref, new: Pref) -> tuple[Pref, list[str]]:
    """R3: merge `new` into `base`. Returns (merged, superseded constraint strings that were replaced)."""
    data = base.model_dump()
    superseded: list[str] = []
    for f in SCALAR_FIELDS:
        nv = getattr(new, f)
        if nv is None:
            continue
        ov = data[f]
        if ov is not None and ov != nv:
            s = cons.scalar_string(f, ov)
            if s:
                superseded.append(s)
        data[f] = nv
    for f in LIST_FIELDS:
        merged = list(data[f])
        merged += [x for x in getattr(new, f) if x not in merged]
        data[f] = merged
    return Pref(**data), superseded


def compute_state(events: list[Event], for_whom: str, query_time: QueryTime,
                  season: Optional[str] = None) -> GoldState:
    """The correct constraints for the final request. `season` like 'DE:12' adds the soft tag 'seasonal:DE:12'."""
    current: dict[str, Pref] = {}
    must_not: list[str] = []
    requests: list[str] = []

    for ev in sorted(events, key=lambda e: e.t):                       # stable for equal t
        if ev.kind == "distractor":
            continue
        pref = soft_only(ev.pref) if ev.kind == "feedback" else ev.pref        # R6
        if not applies(ev, for_whom, query_time):                              # R1, R2
            must_not += cons.to_strings(pref)                      # seen in the chat, must not be applied
            continue
        merged, superseded = merge_latest_wins(current.get(ev.owner, Pref()), pref)   # R3
        current[ev.owner] = merged
        must_not += superseded
        if ev.kind == "conflict_request":
            requests += ev.request

    hard, soft, relaxed = cons.merge(current.values(), season)          # R4 (+ group union, R1)

    conflicts = [f"{item} conflicts with {' and '.join(v)}" for item in requests if (v := onto.violated(item, hard, strict=False))]  # R5

    keep = set(hard) | set(soft) | set(relaxed)
    seen: set[str] = set()
    must_not_apply = [c for c in must_not if c not in keep and not (c in seen or seen.add(c))]

    return GoldState(for_whom=for_whom, hard=hard, soft=soft, must_not_apply=must_not_apply, relaxed=relaxed,
                     conflict="; ".join(conflicts) or None)
