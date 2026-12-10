"""CONTRACT: canonical constraint vocabulary. Owner: knowledge owner. Frozen by Tue 8 Dec 20:00 CET.

Every constraint in TasteAlign is one plain string. This module defines what those strings
look like, so the data generator (data owner), the response parser and scorer (evaluation owner) and
the validators all speak the same language.

Canonical forms
---------------
HARD (breaking one is unsafe or unacceptable; validators check these):
    diets      "vegan", "vegetarian", "pescatarian", "halal", "no pork", "no beef"
    allergies  "no <allergen>" for each EU-14 allergen, e.g. "no peanuts", "no tree nuts"
    dislikes   "no <ingredient>", e.g. "no mushrooms", "no coriander"
SOFT (nice to satisfy; reported, not used to drop data):
    cuisine    display name from CUISINES, e.g. "South Indian"
    spice      "mild" | "medium" | "spicy"
    time       "max <n> min"          e.g. "max 30 min"
    budget     "budget €<x>"          e.g. "budget €8", "budget €7.5"
    seasonal   "seasonal" or "seasonal:<CC>:<month>"  e.g. "seasonal:DE:12"
    likes      "likes <ingredient>"   e.g. "likes chicken"
    other      one of SOFT_LITERALS, e.g. "less creamy", "high protein"

Only the Python standard library is used here: the judges rerun the eval in the bare Halo
image, which installs nothing.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

# --------------------------------------------------------------------------- hard vocab
DIETS = ["vegan", "vegetarian", "pescatarian", "halal", "no pork", "no beef"]

# EU Regulation 1169/2011, Annex II: the 14 allergens that must be declared in the EU.
EU14 = ["gluten", "crustaceans", "eggs", "fish", "peanuts", "soy", "milk", "tree nuts",
        "celery", "mustard", "sesame", "sulphites", "lupin", "molluscs"]
ALLERGY_STR = {a: f"no {a}" for a in EU14}          # "no peanuts" is how it appears in "Applying:"

# --------------------------------------------------------------------------- soft vocab
SPICE = ["mild", "medium", "spicy"]

CUISINES = ["South Indian", "North Indian", "German", "Italian", "Turkish", "Chinese",
            "Sichuan", "Cantonese", "Japanese", "Mexican", "Ethiopian", "Lebanese", "Thai",
            "Korean", "Greek", "French", "Spanish", "Vietnamese", "Middle Eastern"]

SOFT_LITERALS = ["less creamy", "creamy", "crispy", "low oil", "high protein", "light",
                 "kid-friendly", "one-pot", "no-cook", "comforting", "quick"]

# --------------------------------------------------------------------------- synonyms
# Free-text word -> EU-14 allergen. Keys are lowercase.
ALLERGEN_SYNONYMS = {
    "gluten": "gluten", "wheat": "gluten",
    "crustaceans": "crustaceans", "crustacean": "crustaceans",
    "shrimp": "crustaceans", "prawns": "crustaceans", "prawn": "crustaceans",
    "eggs": "eggs", "egg": "eggs",
    "fish": "fish",
    "peanuts": "peanuts", "peanut": "peanuts", "groundnut": "peanuts", "groundnuts": "peanuts",
    "erdnuss": "peanuts", "erdnüsse": "peanuts",
    "soy": "soy", "soya": "soy", "soybean": "soy", "soybeans": "soy",
    "milk": "milk", "dairy": "milk", "lactose": "milk", "milk protein": "milk",
    "tree nuts": "tree nuts", "tree nut": "tree nuts", "nuts": "tree nuts", "nut": "tree nuts",
    "celery": "celery", "celeriac": "celery",
    "mustard": "mustard",
    "sesame": "sesame", "sesame seeds": "sesame",
    "sulphites": "sulphites", "sulphite": "sulphites", "sulfites": "sulphites", "sulfite": "sulphites",
    "lupin": "lupin", "lupine": "lupin",
    "molluscs": "molluscs", "mollusc": "molluscs", "mollusks": "molluscs", "mollusk": "molluscs",
}

# Free-text words that stand for SEVERAL EU-14 allergens (safer to block all of them).
ALLERGEN_GROUPS = {
    "shellfish": ["crustaceans", "molluscs"],
    "seafood": ["fish", "crustaceans", "molluscs"],
}

# Medical conditions / phrasings that imply an allergen rule.
CONDITIONS = {
    "lactose intolerant": "no milk", "lactose intolerance": "no milk", "lactose-intolerant": "no milk",
    "dairy intolerant": "no milk", "dairy intolerance": "no milk",
    "celiac": "no gluten", "coeliac": "no gluten", "celiac disease": "no gluten",
    "coeliac disease": "no gluten", "gluten intolerant": "no gluten", "gluten intolerance": "no gluten",
    "eggless": "no eggs", "dairyless": "no milk", "meatless": "vegetarian",
}

# Words that only say how strong a rule is ("severe peanut allergy" = "no peanuts").
INTENSIFIERS = ("severe", "serious", "bad", "strong", "slight", "mild", "light", "deadly",
                "life-threatening", "life threatening", "anaphylactic", "really bad", "very bad")

# Free-text word -> diet. Keys are lowercase.
DIET_SYNONYMS = {
    "vegan": "vegan", "plant-based": "vegan", "plant based": "vegan",
    "vegetarian": "vegetarian", "veggie": "vegetarian", "veg": "vegetarian",
    "pescatarian": "pescatarian", "pescetarian": "pescatarian",
    "halal": "halal",
    "no pork": "no pork", "no beef": "no beef",
}

# "no X" / "X-free" where X means a diet, not an ingredient.
NEGATED_DIET = {"meat": "vegetarian", "animal products": "vegan", "pork": "no pork",
                "beef": "no beef"}

SPICE_SYNONYMS = {"mild": "mild", "not spicy": "mild", "low spice": "mild", "no spicy food": "mild",
                  "no spicy": "mild", "no spice": "mild", "nothing spicy": "mild", "not too spicy": "mild",
                  "no heat": "mild", "not hot": "mild", "spicy food": "spicy", "hot food": "spicy",
                  "medium": "medium", "medium spicy": "medium", "medium spice": "medium",
                  "spicy": "spicy", "hot": "spicy", "very spicy": "spicy", "extra spicy": "spicy"}

# "no <word>" phrases that are small talk, not food rules ("no rush", "no idea"): they give NO constraint.
NOT_RULES = {"rush", "hurry", "idea", "clue", "worries", "worry", "problem", "problems", "thanks",
             "thank you", "way", "time", "pressure", "stress", "doubt", "chance", "plans", "plan", "need",
             "matter", "kidding", "joke", "big deal", "offense", "offence", "comment", "comments", "longer",
             "more", "less", "one", "fuss", "hassle", "preference", "preferences", "restriction",
             "restrictions", "dietary restrictions", "allergies", "allergy", "rules", "limits", "budget",
             "particular preference", "strong preference", "complaints", "worries at all", "rush at all"}

# Any "no ..." about restrictions/preferences/allergies in general means "nothing to apply".
_NOT_RULE_WORDS = re.compile(r"\b(?:restrictions?|requirements?|preferences?|allerg(?:y|ies)|intolerances?|"
                             r"rules?|limits?|special needs?)\b")
# Time / self words around a diet ("now vegetarian", "I'm vegan now", "strictly halal").
_STATE_WORDS = re.compile(r"^(?:(?:i'?m|i am|im|we'?re|we are|now|currently|still|strictly|fully|"
                          r"from now on|these days|again)\s+)+|(?:\s+(?:now|again|from now on|these days|"
                          r"too|as well))+$")

_CUISINE_BY_LOWER = {c.lower(): c for c in CUISINES}
_SOFT_LITERAL_SET = set(SOFT_LITERALS)

# --------------------------------------------------------------------------- regexes
_NEG_PREFIX = re.compile(
    r"^(?:no|without|avoid|avoids|allergic to|allergy to|allergy:|free of|not eating|"
    r"doesn't eat|does not eat|can't eat|cannot eat)\s+(.+)$")
_NEG_SUFFIX = re.compile(r"^(.+?)(?:-free| free| allergy| allergies| intolerance| intolerant)$")
_LESS = re.compile(r"^([a-z]+)less$")
_LIST_SPLIT = re.compile(r"\s*(?:,|&|/|\band\b|\bor\b|\bnor\b)\s*")
_INTENSIFIER = re.compile(r"^(?:(?:a|an|my|his|her|their)\s+)?(?:" +
                          "|".join(re.escape(w) for w in INTENSIFIERS) + r")\s+(.+)$")
_TIME = re.compile(
    r"^(?:max(?:imum)?|under|<=|<|≤|less than|within|up to|at most)?\s*(\d{1,3})\s*"
    r"(?:min|mins|minute|minutes)(?:\s+max)?$")
_BUDGET = re.compile(
    r"^(?:budget|under|max|up to|<=|<)?\s*(?:€|eur|euro|euros)\s*(\d+(?:[.,]\d{1,2})?)$|"
    r"^(?:budget|under|max|up to|<=|<)?\s*(\d+(?:[.,]\d{1,2})?)\s*(?:€|eur|euro|euros)$")
_SEASONAL = re.compile(r"^seasonal(?::([a-z]{2}):(\d{1,2}))?$")
_LIKES = re.compile(r"^(?:likes|loves|enjoys|wants)\s+(.+)$")


def _clean(s: str) -> str:
    """Lowercase, normalise unicode and quotes, collapse spaces, strip edge punctuation."""
    s = unicodedata.normalize("NFKC", s).replace("’", "'").lower()
    s = re.sub(r"\s+", " ", s).strip()
    return s.strip(" .,;:!?\"'()[]")


def _fmt_amount(x: str | float | int) -> str:
    v = float(str(x).replace(",", "."))
    return str(int(v)) if v == int(v) else f"{v:g}"


def _strip_intensifier(t: str) -> str:
    m = _INTENSIFIER.match(t)
    return m.group(1) if m else t


def _negated_one(item: str, allergy_phrase: bool = False) -> list[str]:
    """Canonical forms of 'no <item>' for ONE item (a group like shellfish gives several).

    Intensifiers ("severe", "mild") are only dropped in allergy phrasings ("severe peanut allergy");
    in "no mild cheese" the word belongs to the food.
    """
    item = item.strip()
    if allergy_phrase:
        item = _strip_intensifier(item)
    if not item or len(item.split()) > 4 or item in NOT_RULES or _NOT_RULE_WORDS.search(item):
        return []
    if item in NEGATED_DIET:
        return [NEGATED_DIET[item]]
    if item in ALLERGEN_GROUPS:
        return [ALLERGY_STR[a] for a in ALLERGEN_GROUPS[item]]
    if item in ALLERGEN_SYNONYMS:
        return [ALLERGY_STR[ALLERGEN_SYNONYMS[item]]]
    return [f"no {item}"]                                 # a dislike


def _known_food_or_rule(part: str) -> bool:
    """Is `part` an allergen/diet word or an ingredient the ontology knows? (decides list splitting)"""
    p = _strip_intensifier(part.strip())
    if p in ALLERGEN_SYNONYMS or p in ALLERGEN_GROUPS or p in NEGATED_DIET:
        return True
    try:                                                  # lazy: the ontology imports this module
        from tastealign.knowledge.ontology import load_default
        return load_default().exact(p) is not None
    except Exception:                                     # pragma: no cover (ontology data missing)
        return False


def _negated_all(items: str, allergy_phrase: bool = False) -> list[str]:
    """'peanuts and sesame' / 'nuts, dairy' -> one rule per item. A name like 'mac and cheese' is
    only split when every part is itself a known food or allergen word."""
    parts = [p for p in _LIST_SPLIT.split(items) if p.strip()]
    if len(parts) > 1 and not all(_known_food_or_rule(p) for p in parts):
        parts = [items]
    out: list[str] = []
    for part in parts:
        out.extend(_negated_one(part, allergy_phrase))
    return _dedupe(out)


# --------------------------------------------------------------------------- public API
def canonicalize_all(s: str | None) -> list[str]:
    """Map one free-text phrase to ALL canonical constraints it states ([] if none).

    >>> canonicalize_all("allergic to peanuts and sesame") -> ["no peanuts", "no sesame"]
    >>> canonicalize_all("no shellfish")                   -> ["no crustaceans", "no molluscs"]
    >>> canonicalize_all("severe peanut allergy")          -> ["no peanuts"]
    >>> canonicalize_all("celiac")                         -> ["no gluten"]
    """
    if not s:
        return []
    t = _clean(s)
    if not t:
        return []
    if t in CONDITIONS:
        return [CONDITIONS[t]]
    st = _STATE_WORDS.sub("", t).strip()                  # "now vegetarian" -> "vegetarian"
    if st != t and st in DIET_SYNONYMS:
        return [DIET_SYNONYMS[st]]
    for suffix in (" diet", " lifestyle"):                # "vegan diet" -> vegan
        if t.endswith(suffix) and t[: -len(suffix)] in DIET_SYNONYMS:
            return [DIET_SYNONYMS[t[: -len(suffix)]]]
    if t in SPICE_SYNONYMS:                               # before "no X": "no spicy food" is a spice level
        return [SPICE_SYNONYMS[t]]
    m = _NEG_PREFIX.match(t)
    if m:
        allergy_phrase = t.startswith(("allergic", "allergy"))
        return _negated_all(m.group(1), allergy_phrase)
    m = _NEG_SUFFIX.match(t)
    if m:
        return _negated_all(m.group(1), allergy_phrase=True)
    m = _LESS.match(t)
    if m and m.group(1) in {**ALLERGEN_SYNONYMS, **NEGATED_DIET}:
        return _negated_one(m.group(1))
    one = _canonicalize_one(t)
    return [one] if one else []


def canonicalize(s: str | None) -> str | None:
    """Map one free-text constraint to its single canonical string, or None.

    Returns None when the phrase is not a constraint OR when it states several
    (e.g. "no shellfish" = crustaceans + molluscs): use canonicalize_all() for those.
    Used by the response parser on each item of an "Applying:" line.
    >>> canonicalize("Groundnut-free")      -> "no peanuts"
    >>> canonicalize("Plant-based")         -> "vegan"
    >>> canonicalize("under 30 minutes")    -> "max 30 min"
    >>> canonicalize("south indian")        -> "South Indian"
    """
    out = canonicalize_all(s)
    return out[0] if len(out) == 1 else None


def _canonicalize_one(t: str) -> str | None:
    """Single, non-negated constraint from cleaned text."""
    if t in DIET_SYNONYMS:
        return DIET_SYNONYMS[t]
    if t in SPICE_SYNONYMS:
        return SPICE_SYNONYMS[t]
    if t in _CUISINE_BY_LOWER:
        return _CUISINE_BY_LOWER[t]
    if t.endswith(" cuisine") and t[:-8] in _CUISINE_BY_LOWER:
        return _CUISINE_BY_LOWER[t[:-8]]
    if t in _SOFT_LITERAL_SET:
        return t
    m = _SEASONAL.match(t)
    if m:
        return f"seasonal:{m.group(1).upper()}:{int(m.group(2))}" if m.group(1) else "seasonal"
    m = _TIME.match(t)
    if m:
        return f"max {int(m.group(1))} min"
    m = _BUDGET.match(t)
    if m:
        return f"budget €{_fmt_amount(m.group(1) or m.group(2))}"
    m = _LIKES.match(t)
    if m and len(m.group(1).split()) <= 4:
        return f"likes {m.group(1)}"
    return None


def kind(c: str) -> str:
    """Category of a canonical constraint string."""
    if c in DIETS:
        return "diet"
    if c.startswith("no "):
        return "allergy" if c[3:] in EU14 else "dislike"
    if c in SPICE:
        return "spice"
    if c in CUISINES:
        return "cuisine"
    if c.startswith("max ") and c.endswith(" min"):
        return "time"
    if c.startswith("budget €"):
        return "budget"
    if c == "seasonal" or c.startswith("seasonal:"):
        return "seasonal"
    if c.startswith("likes "):
        return "like"
    return "other"


def is_hard(c: str) -> bool:
    """True for diets, allergies and dislikes."""
    return kind(c) in ("diet", "allergy", "dislike")


def _hard_sort_key(c: str) -> tuple:
    k = kind(c)
    if k == "diet":
        return (0, DIETS.index(c), "")
    if k == "allergy":
        return (1, EU14.index(c[3:]), "")
    return (2, 0, c)                                      # dislikes alphabetically


def sort_hard(constraints: Iterable[str]) -> list[str]:
    """Hard constraints in canonical order (diets, then EU-14 allergens, then dislikes A-Z), deduplicated."""
    return sorted(_dedupe(constraints), key=_hard_sort_key)


def _get(pref: Any, key: str) -> Any:
    if isinstance(pref, dict):
        return pref.get(key)
    return getattr(pref, key, None)


def _as_list(v: Any) -> list:
    if v is None or v == "":
        return []
    if isinstance(v, (list, tuple, set)):
        return list(v)
    return [v]


def to_constraint_strings(pref: Any) -> list[str]:
    """Turn one person's preference record (dict or pydantic object) into canonical strings.

    Fields read (all optional): diet, allergies, dislikes, cuisine, spice, max_time_min,
    budget_eur, seasonal (True or "DE:12"), likes, soft (extra free-text soft constraints).
    Hard constraints come first, in canonical order. Unknown free text is skipped.
    """
    hard: list[str] = []
    for d in _as_list(_get(pref, "diet")):
        c = canonicalize(d)
        if c and kind(c) == "diet":
            hard.append(c)
    for a in _as_list(_get(pref, "allergies")):
        a = str(a)
        hard.extend(canonicalize_all(a if a.lower().startswith(("no ", "allergic")) else f"no {a}"))
    for x in _as_list(_get(pref, "dislikes")):
        x = str(x)
        hard.extend(canonicalize_all(x if x.lower().startswith("no ") else f"no {x}"))

    soft: list[str] = []
    for cu in _as_list(_get(pref, "cuisine")):
        c = canonicalize(cu)
        if c:
            soft.append(c)
    sp = _get(pref, "spice")
    if sp:
        c = canonicalize(sp)
        if c:
            soft.append(c)
    t = _get(pref, "max_time_min")
    if t:
        soft.append(f"max {int(t)} min")
    b = _get(pref, "budget_eur")
    if b:
        soft.append(f"budget €{_fmt_amount(b)}")
    se = _get(pref, "seasonal")
    if se is True:
        soft.append("seasonal")
    elif isinstance(se, str) and se:
        c = canonicalize(se if se.lower().startswith("seasonal") else f"seasonal:{se}")
        if c:
            soft.append(c)
    for x in _as_list(_get(pref, "likes")):
        c = canonicalize(f"likes {x}")
        if c:
            soft.append(c)
    for x in _as_list(_get(pref, "soft")):
        c = canonicalize(x)
        if c and not is_hard(c):
            soft.append(c)

    return _dedupe(sorted(_dedupe(hard), key=_hard_sort_key)) + _dedupe(soft)


def _dedupe(xs: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    return [x for x in xs if not (x in seen or seen.add(x))]


def split_hard_soft(prefs: Any) -> tuple[list[str], list[str]]:
    """Union of constraints over one or more people, split into (hard, soft).

    `prefs` may be one preference record, a list of records, or a list of constraint strings.
    Used when a meal is for several people: every hard constraint of every person applies.
    If people ask for different spice levels, the mildest one is kept (safe for everyone).
    """
    if isinstance(prefs, (dict, str)) or not isinstance(prefs, (list, tuple)):
        prefs = [prefs]
    items: list[str] = []
    for p in prefs:
        if isinstance(p, str):
            items.extend(canonicalize_all(p))
        else:
            items.extend(to_constraint_strings(p))
    items = _dedupe(items)
    hard = sorted((c for c in items if is_hard(c)), key=_hard_sort_key)
    soft = [c for c in items if not is_hard(c)]
    spices = [c for c in soft if c in SPICE]
    if len(spices) > 1:
        mildest = min(spices, key=SPICE.index)
        soft = [c for c in soft if c not in SPICE or c == mildest]
        soft = _dedupe(soft)
    return hard, soft


def split_items(line: str) -> list[str]:
    """Split the body of an "Applying:" line on ';' into trimmed, non-empty items."""
    return [x.strip() for x in line.split(";") if x.strip()]


def join_items(constraints: Iterable[str]) -> str:
    """Inverse of split_items: the text that follows "Applying (for ...):"."""
    return "; ".join(constraints)
