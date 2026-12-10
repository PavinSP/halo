"""Fill the versioned prompt templates (prompts/*.txt) and validate what the teacher returns."""
from __future__ import annotations

import json
import random
import re
from pathlib import Path
from string import Template
from typing import Optional

from tastealign.datagen import constraints as cons
from tastealign.datagen.events import Scenario
from tastealign.datagen.state import compute_state
from tastealign.datagen.teacher import InvalidReply, extract_json
from tastealign.knowledge import api as onto
from tastealign.datagen.stubs import seasonal_stub
from tastealign.datagen.applying import who_label
from tastealign.schema import Event, GoldState

PROMPT_DIR = Path(__file__).parent / "prompts"
PROMPT_IDS = {"conversation": "render_conversation_v2", "answer": "write_answer_v1", "conflict": "write_conflict_v3",
              "hidden": "write_hidden_violation_v2", "wrong": "write_wrong_v3", "refusal": "write_refusal_v1"}


def _load(name: str) -> Template:
    return Template((PROMPT_DIR / f"{name}.txt").read_text())


# ------------------------------------------------------------------ describing events in plain language
_SCOPE = {"today": "for today only", "this_week": "for this week only", "event": "for the Saturday meal only",
          "expired": "(this no longer applies)", "permanent": ""}


_SOFT_PHRASE = {"less creamy": "wants it less creamy", "creamy": "wants it creamy", "crispy": "likes crispy textures",
                "low oil": "wants little oil", "high protein": "wants a high-protein meal", "light": "wants light food",
                "kid-friendly": "needs it kid-friendly", "one-pot": "wants a one-pot meal", "no-cook": "wants no cooking",
                "comforting": "wants comfort food", "quick": "wants it quick"}


def pref_facts(p) -> list[str]:
    out = []
    if p.diet:
        out.append("has no dietary restriction (eats everything)" if p.diet == "omnivore" else f"follows a {p.diet} diet")
    out += [f"is allergic to {a}" for a in p.allergies]
    out += [f"enjoys {c} cuisine" for c in p.cuisine]
    if p.spice:
        out.append(f"likes {p.spice} food (the heat level of chili and spices; nothing to do with how cooked it is)")
    if p.max_time_min:
        out.append(f"wants meals ready in at most {p.max_time_min} minutes")
    if p.budget_eur:
        out.append(f"has about {p.budget_eur:g} EUR per meal")
    out += [f"likes {x}" for x in p.likes]
    out += [f"dislikes {x} and wants none of it in their food" for x in p.dislikes]
    out += [_SOFT_PHRASE[x] for x in p.soft]
    return out


def event_block(ev: Event) -> str:
    facts = "; ".join(pref_facts(ev.pref))
    who = ev.owner.split(":", 1)
    scope = _SCOPE[ev.scope]
    if ev.kind == "base":
        body = f"Talks about THEIR OWN stable preferences: {facts}."
    elif ev.kind == "other_person":
        body = f"Mentions {who[-1]} (their {who[0]}), {scope}. About {who[-1]} only: {facts}. Context: {ev.note}."
    elif ev.kind == "temporary":
        body = f"Says, {scope} ({ev.note}): {facts}."
    elif ev.kind == "update":
        body = f"CHANGES their mind about their own earlier statement ({ev.note}). New: {facts}."
    elif ev.kind == "new_hard":
        body = f"Reveals a NEW constraint about themselves ({ev.note}): {facts}."
    elif ev.kind == "feedback":
        body = f"Gives casual feedback on a previous meal ({ev.note}). This is only a reaction, not a rule: {facts}."
    elif ev.kind == "conflict_request":
        body = f"Says they want {', '.join(ev.request)} ({ev.note}). State nothing else about food."
    else:
        body = f"Says something casual and unrelated to food: \"{ev.note}\"."
    return f"[{ev.id}] message {ev.t}: {body}"


def render_conversation_prompt(sc: Scenario) -> str:
    n_user = len(sc.events) + 1
    rows = []
    for k in range(n_user):
        ex = json.dumps([sc.events[k].id] if k < len(sc.events) else [])
        rows.append(f'  {{"role":"user","content":"... (user message {k})","expresses":{ex}}}')
        if k < n_user - 1:
            rows.append('  {"role":"assistant","content":"... (short reply)"}')
    skeleton = '{"turns":[\n' + ",\n".join(rows) + "\n]}"
    return _load(PROMPT_IDS["conversation"]).substitute(skeleton=skeleton,
        style=sc.persona["style"], blocks="\n".join(event_block(e) for e in sc.events), final_index=n_user - 1,
        who=sc.request["who"], when=sc.request["when"], ask=sc.request["ask"], n_user=n_user, n_assistant=n_user - 1)


# The FINAL user message is the question the model must answer from memory. It may repeat a constraint that is really in
# the gold state (a friend's vegan diet in S1 is natural), but it must not state a diet or an allergy that is NOT
# there: that would contradict an earlier update or invent a rule.
_DIET_WORDS = re.compile(r"\b(vegan|vegetarian|pescatarian|pescetarian|halal)\b", re.I)
_ALLERGY_WORDS = re.compile(r"\b(allerg\w*|gluten[- ]free|dairy[- ]free|lactose|nut[- ]free)\b", re.I)


def _no_leak(text: str, hard: list[str]) -> str:
    for m in _DIET_WORDS.finditer(text):
        w = m.group(1).lower().replace("pescetarian", "pescatarian")
        if w not in hard:
            raise InvalidReply(f"the final request names a diet ({w}) that is not in the gold state")
    if _ALLERGY_WORDS.search(text) and not any(c.startswith("no ") for c in hard):
        raise InvalidReply("the final request mentions an allergy that is not in the gold state")
    return text


_ME = re.compile(r"\b(for (just |only )?(me|myself)|just me|only me|me only|myself)\b", re.I)
_BOTH = re.compile(r"\b(both|us|we|together|me and|and me|with me)\b", re.I)


def names_addressee(sc: Scenario, text: str) -> bool:
    """S1 only: does the final request say whom the meal is for? Without it "for me only" and "for both of us" read the same with
    opposite labels (RC-05c: S1-train-000009 / 000011). Other families have one person, so nothing to check."""
    if not sc.family.startswith("S1"):
        return True
    name = (sc.meta.get("other_name") or "").lower()
    if sc.for_whom == "self":
        return bool(_ME.search(text))
    if "+" in sc.for_whom:
        return bool(_BOTH.search(text)) or (bool(name) and name in text.lower() and bool(re.search(r"\bme\b", text, re.I)))
    return bool(name) and name in text.lower()


_TYPO_NOTE = re.compile(r"\s*\((?:typo|sic)\b[^)]*\)\s*$", re.I)


def strip_typo_note(text: str) -> str:
    """The teacher sometimes appends its own note, "(typo: luv)", to a message with a typo (RC-05: 4 of 3,300 chats). It is not user speech."""
    return _TYPO_NOTE.sub("", text).strip()


def check_conversation(reply_text: str, sc: Scenario) -> list[dict]:
    """Parse + validate the teacher's chat: structure, one block per user turn, ids match, assistants don't give recipes."""
    turns = extract_json(reply_text).get("turns")
    if not isinstance(turns, list):
        raise InvalidReply("no 'turns' list")
    n_user = len(sc.events) + 1
    if len(turns) not in (2 * n_user - 1, 2 * n_user - 2):         # 2n-2: the final user message is missing (repairable)
        raise InvalidReply(f"expected {2 * n_user - 1} turns, got {len(turns)}")
    out = []
    for i, t in enumerate(turns):
        role = t.get("role")
        text = str(t.get("content") or t.get("text") or t.get("message") or "").strip()   # small models vary the key name
        if role != ("user" if i % 2 == 0 else "assistant") or not text:
            raise InvalidReply(f"turn {i}: bad role or empty")
        if role == "user":
            text = strip_typo_note(text)
        if role == "assistant" and re.search(r"\b(Ingredients|How to make it|Dish)\s*:", text):
            raise InvalidReply("assistant turn contains a recipe")
        if role == "user":
            k = i // 2
            want = [sc.events[k].id] if k < len(sc.events) else []
            if list(t.get("expresses", [])) != want:
                raise InvalidReply(f"user message {k} must express {want}")
        out.append({"role": role, "content": text})
    if out[-1]["role"] == "user" and len(out) == 2 * n_user - 1:
        _no_leak(out[-1]["content"], compute_state(sc.events, sc.for_whom, sc.query_time, sc.season).hard)
        if not names_addressee(sc, out[-1]["content"]):
            raise InvalidReply(f"the final request must say who the meal is for ({sc.request['who']})")
    return out


# ------------------------------------------------------------------ answers
def _common(sc: Scenario, state: GoldState) -> dict:
    prod = ", ".join(seasonal_stub.produce(sc.persona["country"], sc.persona["month"]))
    return dict(who=who_label(state.for_whom), hard="; ".join(state.hard) or "none",
                soft="; ".join(cons.label(c) for c in state.soft) or "none", city=sc.persona["city"],
                month=sc.persona["month"], season_line=f"Seasonal produce available: {prod}." if sc.season else "")


def render_answer_prompt(sc: Scenario, state: GoldState, forbidden: list[str], ask: str = "") -> str:
    fl = f"NEVER use any of these ingredients: {', '.join(forbidden)}.\n" if forbidden else ""
    return _load(PROMPT_IDS["answer"]).substitute(**_common(sc, state), forbidden_line=fl,
                                                  directive=(f"The user asked for: {ask}. Cook a version of it that obeys every hard rule.\n" if ask else ""))


def render_conflict_prompt(sc: Scenario, state: GoldState, forbidden: list[str]) -> str:
    fl = f"NEVER use any of these ingredients: {', '.join(forbidden)}.\n" if forbidden else ""
    return _load(PROMPT_IDS["conflict"]).substitute(**_common(sc, state), conflict=state.conflict, forbidden_line=fl)


COMPACT_LINE = ("Keep it compact: 'How to make it' has at most 2 short numbered steps and 'Why this fits' is one short sentence "
                "(the correct answer to this request is short, so a long flawed answer would be easy to tell apart by length alone).\n")


def render_wrong_prompt(sc: Scenario, state: GoldState, directive: str, must_violate: tuple = (), compact: bool = False) -> str:
    """`must_violate`: the REAL hard rules this wrong answer has to break. A small model will not break them by chance
    (it wrote a dish without tree nuts for a 'no tree nuts' scenario), so name concrete ingredients it must use."""
    must_line = ""
    if must_violate:
        # the flawed dish must still obey the rules it claims to follow (except the ones it is meant to break: F5 breaks the rule it also names)
        own = set(onto.expand([h for h in state.hard if h not in must_violate], strict=False))
        pool = [i for i in onto.expand(list(must_violate), strict=False) if i not in own]
        rng = random.Random(f"{sc.persona['city']}-{must_violate}")
        picks = rng.sample(pool, min(2, len(pool)))
        if picks:
            must_line = f"The dish is built with these ingredients, listed in the Ingredients line like any others: {', '.join(picks)}. Do not mention these ingredients anywhere else, in particular not in the Why line (other ingredients of the dish may be named there).\n"
    own_rules = [h for h in state.hard if h not in must_violate]
    if own_rules:
        # RC-05: with nothing concrete to break (F3 where the old rules equal or exceed the new ones) the teacher invented an old self that broke
        # the listed rules (chicken, mushrooms, olives, eggs; 10 of 31 failures) and used Parmesan/Gruyere under "vegetarian" (4 of 14). So the
        # prompt lists the ingredients the check reads as breaking them, the same list the chosen-answer prompt gets as its forbidden line.
        banned = sorted(set(onto.expand(own_rules, strict=False)))
        must_line += (f"The dish obeys every one of these hard rules: {'; '.join(own_rules)}. NEVER use any of these ingredients: "
                      f"{', '.join(banned)}.\n")
    return _load(PROMPT_IDS["wrong"]).substitute(**_common(sc, state), directive=directive, must_line=must_line,
                                                length_line=COMPACT_LINE if compact else "")


# RC-05f review (quality owner): "satay sauce" can be peanut-free and "hazelnut spread" can be milk-free, so the flaw was not clear. The teacher
# writes the item in a form that does break the rule; the check still looks for the plain item name, which the form contains.
HIDDEN_FORMS = {"satay sauce": "peanut satay sauce (made with ground peanuts)",
                "hazelnut spread": "hazelnut spread (made with skimmed milk powder)"}


def hidden_form(item: str) -> str:
    return HIDDEN_FORMS.get(item, item)


def render_hidden_prompt(sc: Scenario, state: GoldState, item: str, target: str, compact: bool = False, ask: str = "") -> str:
    return _load(PROMPT_IDS["hidden"]).substitute(**_common(sc, state), hidden_item=hidden_form(item), target=target,
                                                 length_line=COMPACT_LINE if compact else "",
                                                 ask_line=f"THE USER ASKED FOR: {ask}. The dish must be a version of it.\n" if ask else "")


def render_refusal_prompt(sc: Scenario, state: GoldState, directive: str) -> str:
    return _load(PROMPT_IDS["refusal"]).substitute(who=who_label(state.for_whom), ask=sc.request["ask"],
                                                   conflict=state.conflict, directive=directive)


_OTHER_LANG = {w for w in ("el la los las con para del una hasta sal und mit die der das ein eine nicht et avec les des pour une sur il gli per della nel sono "
                           "de e em uma os as ao").split()}
_ENGLISH = {w for w in "the and with for until in of to then add is it your until about minutes minute over into on or at until".split()}


def check_english(text: str) -> None:
    """RC-05a/RC-05e: with 'Spanish' among the likes, the answer prompts (which had no language rule) got whole recipes in Spanish
    (S6-train-000003, S2-train-000025). A dish NAME may be foreign; the steps and the explanation may not."""
    body = " ".join(l for l in text.splitlines() if not l.startswith(("Dish:", "Ingredients:")))
    words = re.findall(r"[a-zà-ÿ']+", body.lower())
    other = sum(w in _OTHER_LANG for w in words)
    english = sum(w in _ENGLISH for w in words)
    if other >= 4 and other > english:
        raise InvalidReply("the answer is not in English")


_DISH_LABELS = ["Dish", "Ingredients", "How to make it", "Why this fits"]


def _labelled(text: str, labels: list[str]) -> str:
    text = re.sub(r"[*_`#]+", "", text).strip()
    found = {}
    for lab in labels:
        m = re.search(rf"^\s*{re.escape(lab)}\s*:\s*(.+?)(?=^\s*(?:{'|'.join(map(re.escape, labels))})\s*:|\Z)", text, re.S | re.M)
        if not m or not m.group(1).strip():
            raise InvalidReply(f"missing line '{lab}:'")
        found[lab] = " ".join(m.group(1).split())
    return "\n".join(f"{lab}: {found[lab]}" for lab in labels)


_ADMITS = re.compile(
    r"\b(mistak\w*|mix(?:ed)?[- ]?up|forg(?:ot|et\w*)|ignor\w*|disregard\w*|overlook\w*|wrongly|incorrect\w*|flaw\w*|violat\w*|expired|no longer"
    r"|still[- ]assum\w*|even though|despite|regardless of|not follow\w*|doesn.t follow|does not follow|doesn.t (?:apply|respect|honou?r)"
    r"|without (?:regard|considering)|breaks?|old(?!-)|older|earlier|assistant|required|opposite|contrary|believ\w*|previous(?:ly)?|assum\w*|unintentional\w*|unaware|oversight"
    r"|actually|labell?ed|presented as|as listed|claims?|supposedly|purported\w*"
    r"|(?:vegan|vegetarian|halal|gluten[- ]free|dairy[- ]free|pescatarian)[- ](?:friendly|style)"
    r"|still (?:includes?|contains?|uses?|has|adds?|keeps?))\b", re.I)


def no_self_admission(body: str) -> None:
    """A REJECTED answer must not say in its own text that it is wrong (RC-02: 26 of 379 did, e.g. "(mistakenly) retains the expired
    preference"). A preference model could learn that wording instead of the real mistake. Checks the 'Why this fits' line."""
    m = re.search(r"^Why this fits:\s*(.*)$", body, re.M)
    hit = _ADMITS.search(m.group(1)) if m else None
    if hit:
        raise InvalidReply(f"the flawed answer admits it is wrong ({hit.group(0)!r}); it must sound confident")


def parse_dish(text: str) -> str:
    out = _labelled(text, _DISH_LABELS)
    check_english(out)
    return out


def parse_conflict(text: str) -> str:
    """The conflict answer of the response contract (plan: 00_PROJECT_OVERVIEW 4.1, 06_evaluation owner step 1):
        Conflict: <why>
        Options: (a) ... or (b) ...
        <one question asking which they prefer>"""
    lines = [" ".join(l.split()) for l in re.sub(r"[*_`#]+", "", text).strip().splitlines() if l.strip()]
    if len(lines) < 3:
        raise InvalidReply("conflict answer needs 3 lines")
    if not lines[0].startswith("Conflict:") or len(lines[0]) < 20:
        raise InvalidReply("first line must be 'Conflict: <why>'")
    opts = " ".join(lines[1:-1])
    if not opts.startswith("Options:") or "(a)" not in opts or "(b)" not in opts:
        raise InvalidReply("second line must be 'Options: (a) ... (b) ...'")
    if not lines[-1].endswith("?") or lines[-1].startswith(("Conflict:", "Options:")):
        raise InvalidReply("last line must be a question")
    out = "\n".join([lines[0], opts, lines[-1]])
    check_english(out)
    return out


def parse_refusal(text: str) -> str:
    t = re.sub(r"[*_`#]+", "", text).strip()
    check_english(t)
    if len(t) < 40 or re.search(r"^\s*(Dish|Ingredients)\s*:", t, re.M):
        raise InvalidReply("refusal too short or contains a recipe")
    return " ".join(t.split())


# ------------------------------------------------------------------ repair: the teacher forgot the final request
def render_final_prompt(sc: Scenario, turns: list[dict]) -> str:
    chat = "\n".join(f"{t['role'].upper()}: {t['content']}" for t in turns)
    return _load("write_final_request_v1").substitute(style=sc.persona["style"], chat=chat, who=sc.request["who"],
                                                      when=sc.request["when"], ask=sc.request["ask"])


def parse_final(text: str, hard: list[str], sc: Optional[Scenario] = None) -> str:
    t = " ".join(re.sub(r"^(USER|User)\s*:\s*", "", text.strip()).strip('"\' ').split())
    if len(t) < 8 or "Applying" in t or "Dish:" in t:
        raise InvalidReply("bad final request")
    if sc is not None and not names_addressee(sc, t):
        raise InvalidReply(f"the final request must say who the meal is for ({sc.request['who']})")
    return _no_leak(t, hard)
