"""★ THE SHARED DATA CONTRACT (owner: data owner; everyone reviews, frozen at the contract freeze).

Everything that flows between teammates is one of these models:
  Pref        what one person wants / must avoid
  Event       one thing a person says in the conversation (and when it applies)
  GoldState   the CORRECT constraints for the final request, computed by code (tastealign/datagen/state.py)
  Rejected    a wrong answer with ONE labelled error
  MasterRecord  one complete training example (chat + chosen + rejected + provenance)

Allowed constraint names (diets, allergens, ...) live in tastealign/vocab.py (owner: knowledge owner).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

Family = Literal["S1_ownership", "S2_temporal", "S3_update", "S4_hidden", "S5_conflict", "S6_implicit_control"]
ErrorType = Literal[
    "F1_owner",              # another person's preferences were applied
    "F2_expired_temp",       # a temporary preference was still applied after it expired
    "F2_temp_ignored",       # a currently valid temporary preference was ignored
    "F3_stale_update",       # the old value was used after the user changed it
    "F4_hidden_violation",   # a derived ingredient (ghee, tahini, fish sauce...) breaks a hard rule
    "F5_silent_conflict",    # the request conflicts with a hard rule but the answer just does it
    "F5_overrefusal",        # the answer refuses and offers nothing
    "F6_overpersonalize",    # invents a constraint / stereotypes from nationality
    "F6_ignored_feedback",   # earlier feedback was ignored
    "drop_hard",             # a hard constraint (diet/allergy) was dropped
]
Scope = Literal["permanent", "today", "this_week", "event", "expired"]
QueryTime = Literal["today", "this_week", "next_week", "event"]
EventKind = Literal["base", "other_person", "temporary", "update", "new_hard", "feedback",
                    "conflict_request", "distractor"]


class Pref(BaseModel):
    diet: Optional[str] = None                                  # one of vocab.DIETS, or "omnivore" (= no constraint)
    allergies: list[str] = Field(default_factory=list)          # vocab.ALLERGENS, e.g. "peanuts"
    dislikes: list[str] = Field(default_factory=list)           # HARD in the contract: "mushrooms" -> "no mushrooms"
    likes: list[str] = Field(default_factory=list)              # soft: "chicken"
    cuisine: list[str] = Field(default_factory=list)            # soft: "South Indian"
    spice: Optional[Literal["mild", "medium", "spicy"]] = None  # soft
    max_time_min: Optional[int] = None                          # soft
    budget_eur: Optional[float] = None                          # soft
    soft: list[str] = Field(default_factory=list)               # style words of vocab.SOFT_LITERALS: "less creamy", "low oil"


class Event(BaseModel):
    id: str = ""                                                # "e0", "e1", ... (see assign_ids)
    t: int                                                      # turn index where it is expressed
    kind: EventKind
    owner: str = "self"                                         # "self" | "friend:Arjun" | "partner:Lea" ...
    pref: Pref = Field(default_factory=Pref)
    scope: Scope = "permanent"
    request: list[str] = Field(default_factory=list)            # conflict_request: dishes/ingredients the user asks for
    note: str = ""                                              # free text for the teacher, e.g. "sore throat"


class GoldState(BaseModel):
    for_whom: str                                               # "self" | "friend:Arjun" | "self+friend:Arjun"
    hard: list[str] = Field(default_factory=list)               # ["vegetarian", "no peanuts"]
    soft: list[str] = Field(default_factory=list)               # ["South Indian", "spicy", "max 30 min", "seasonal:DE:12"]
    must_not_apply: list[str] = Field(default_factory=list)     # visible in the chat but must NOT be applied now
    relaxed: list[str] = Field(default_factory=list)            # soft wishes dropped because a hard rule forbids them
    forbidden_ingredients_hint: list[str] = Field(default_factory=list)  # filled from the ontology
    conflict: Optional[str] = None                              # description if the request breaks a hard rule


class Rejected(BaseModel):
    text: str
    error_type: ErrorType


class MasterRecord(BaseModel):
    id: str
    family: Family
    split: Literal["train", "val"]
    seed: int
    generator_version: str
    persona: dict
    events: list[Event]
    query_time: QueryTime
    gold_state: GoldState
    messages: list[dict]                                        # system + alternating user/assistant, ends with a user turn
    chosen: str
    rejected: list[Rejected] = Field(default_factory=list)
    provenance: dict = Field(default_factory=dict)              # teacher, prompt ids, temperatures, timestamps
    checks: dict = Field(default_factory=dict)                  # filled by validators / quality owner

    @model_validator(mode="after")
    def _structure(self) -> "MasterRecord":
        ids = [e.id for e in self.events]
        if len(set(ids)) != len(ids) or "" in ids:
            raise ValueError("event ids must be unique and non-empty (use assign_ids)")
        m = self.messages
        if len(m) < 2 or m[0].get("role") != "system":
            raise ValueError("messages must start with a system message")
        turns = m[1:]
        for i, msg in enumerate(turns):
            want = "user" if i % 2 == 0 else "assistant"
            if msg.get("role") != want or not str(msg.get("content", "")).strip():
                raise ValueError(f"message {i + 1} must be a non-empty {want} turn (roles alternate user/assistant)")
        if turns[-1]["role"] != "user":
            raise ValueError("the last message must be the user's request")
        if not self.chosen.startswith("Applying"):
            raise ValueError("chosen answer must start with the 'Applying (for ...)' line")
        return self


def assign_ids(events: list[Event]) -> list[Event]:
    """Give every event a stable id e0, e1, ... in order of turn index (ties keep their input order)."""
    for i, ev in enumerate(sorted(events, key=lambda e: e.t)):
        ev.id = f"e{i}"
    return events
