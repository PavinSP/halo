"""The food-knowledge interface used by the data generator. Owner: knowledge owner.

Drop-in replacement for `tastealign/datagen/stubs/ontology_stub.py` (same function names):

    from tastealign.knowledge import api as onto

    onto.violated("tahini", ["no sesame", "vegan"])          -> ["no sesame"]
    onto.text_violates("tofu, oyster sauce, garlic", ["vegan"]) -> ["vegan"]
    onto.expand(["no milk"])                                 -> ingredient names that break it
    onto.hidden_violators(["vegan"])                         -> ["casein", "ghee", "honey", ...]
    onto.scan_tags("ghee, rice")                             -> {"milk", "animal"}
    onto.DISHES                                              -> dish names from dishes.csv

strict (default True): '?' labels (may contain / unsure, e.g. bread = milk?) count as violations.
Use strict=True to check that a CHOSEN answer is safe. Use strict=False where only certain
violations should count: likes/relaxed, and checking that a WRONG answer really breaks its rule.

Unknown items never count as violations (except a disliked word written out); unknown_items() lists them.
Standard library only.
"""
from __future__ import annotations

from tastealign import vocab
from tastealign.knowledge.ontology import load_default

_ONTO = load_default()
DISHES: frozenset[str] = frozenset(_ONTO.dishes)


def text_violates(text: str, hard: list[str], strict: bool = True, expand_dishes: bool = True) -> list[str]:
    """Which hard constraints does an ingredient list / dish / short text break? (in the order of `hard`)

    Uses the shared qualifier rules of knowledge/normalize.parse_mentions: "no tahini", "without egg",
    "gluten-free gochujang" and "vegan X" are handled; longest known name first ("coconut milk" is not
    milk); a dish name alone ("pad thai") stands for its usual ingredients, a variant ("veggie paella")
    doesn't. With expand_dishes=False a dish name is read literally (no classic recipe): "butter chicken"
    still contains chicken, "miso soup" is only miso.
    """
    pairs, unknown = _ONTO.resolve(text, expand_dishes)
    out = []
    for h in hard:
        if any(_ONTO.violates(i, h, strict, mention=m) for m, i in pairs):
            out.append(h)
            continue
        dislikes = [c for c in (vocab.canonicalize_all(h) or [h]) if vocab.kind(c) == "dislike"]
        if any(_ONTO.dislike_reason(c, None, m) for c in dislikes for m in unknown):
            out.append(h)                              # a disliked food the table doesn't list
    return out


def violated(item: str, hard: list[str], strict: bool = True) -> list[str]:
    """Which hard constraints does this ONE ingredient or dish break? ([] = none, or unknown item)"""
    return text_violates(item, hard, strict)


def expand(hard: list[str], strict: bool = True) -> list[str]:
    """Every known INGREDIENT (not dish) that breaks at least one hard constraint (sorted)."""
    return _ONTO.expand(hard, strict)


def hidden_violators(hard: list[str], strict: bool = True) -> list[str]:
    """Hidden/derived ingredients (name doesn't reveal it) that break a hard constraint (sorted)."""
    return sorted(i.name for i in _ONTO.ingredients
                  if i.hidden and any(_ONTO.violates(i, h, strict) for h in hard))


def unknown_items(text: str) -> list[str]:
    """Mentions in `text` that the ontology doesn't know (to count, and to add to the table)."""
    return [m.text for m in _ONTO.resolve(text)[1]]


def scan_tags(text: str, strict: bool = True) -> set[str]:
    """Tags of everything named in `text`: EU-14 allergens it contains, plus 'animal' (not vegan),
    'meat' (not pescatarian), 'pork', 'beef', 'alcohol_or_gelatin' (halal concern).
    With strict=True, '?' (may contain / unsure) also adds the tag."""
    ok = {"1"} if strict else {"1", "?"}            # flag values that count as "safe"
    has = {"1", "?"} if strict else {"1"}           # flag values that count as "contains"
    tags: set[str] = set()
    for _, i in _ONTO.resolve(text)[0]:
        tags |= set(i.allergens) | (set(i.maybe_allergens) if strict else set())
        if i.vegan not in ok:
            tags.add("animal")
        if i.pescatarian not in ok:
            tags.add("meat")
        if i.pork in has:
            tags.add("pork")
        if i.beef in has:
            tags.add("beef")
        if i.halal_concern in has:
            tags.add("alcohol_or_gelatin")
    return tags
