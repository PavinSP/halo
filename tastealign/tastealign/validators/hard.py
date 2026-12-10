"""Hard-constraint validator: does an ingredient list break an allergy, diet or dislike?
Owner: knowledge owner. Used by data generation (drop unsafe "chosen" answers, confirm "rejected"
ones fail) and by the eval scorer (Hard-Violation Rate). Standard library only.

    check_hard(["basmati rice", "2 tbsp ghee", "cumin"], ["vegan"])
    -> [{"ingredient": "ghee", "raw": "2 tbsp ghee", "constraint": "vegan",
         "reason": "not vegan", "certain": True}]
"""
from __future__ import annotations

from tastealign import vocab
from tastealign.knowledge.ontology import Ontology, load_default

UNKNOWN = "UNKNOWN"


def check_hard(ingredients: list[str], hard: list[str], onto: Ontology | None = None) -> list[dict]:
    """One dict per violation. Unknown ingredients are reported with constraint=None, reason=UNKNOWN.

    `certain` is False when the violation comes from a '?' label (may contain / unsure).
    Soft constraints in `hard` are ignored.
    """
    onto = onto or load_default()
    rules: list[str] = []
    for c in hard:
        rules.extend(vocab.canonicalize_all(c) or [c])
    rules = [c for c in dict.fromkeys(rules) if vocab.is_hard(c)]
    out: list[dict] = []
    for raw in ingredients:
        pairs, unknown = onto.resolve(raw)              # applies "no X", "X-free", "vegan X" (normalize.py)
        for m in unknown:
            hit = [c for c in rules if vocab.kind(c) == "dislike" and onto.dislike_reason(c, None, m)]
            for c in hit:
                out.append({"ingredient": m.text, "raw": raw, "constraint": c,
                            "reason": onto.dislike_reason(c, None, m), "certain": True})
            if not hit:
                out.append({"ingredient": m.text, "raw": raw, "constraint": None, "reason": UNKNOWN,
                            "certain": False})
        for m, ing in pairs:
            for c in rules:
                reason = onto.violation_reason(ing, c, True, mention=m)
                if reason:
                    out.append({"ingredient": ing.name, "raw": raw, "constraint": c,
                                "reason": reason, "certain": "uncertain" not in reason})
    return out


def violations(results: list[dict]) -> list[dict]:
    """Only the real violations (drops UNKNOWN entries)."""
    return [r for r in results if r["reason"] != UNKNOWN]


def unknowns(results: list[dict]) -> list[str]:
    return [r["raw"] for r in results if r["reason"] == UNKNOWN]


def is_hard_ok(ingredients: list[str], hard: list[str], onto: Ontology | None = None) -> bool:
    """True if no known ingredient breaks a hard constraint (unknowns are reported separately)."""
    return not violations(check_hard(ingredients, hard, onto))


def unknown_rate(ingredients: list[str], onto: Ontology | None = None) -> float:
    """Share of ingredient mentions the ontology doesn't recognise (0.0 for an empty list)."""
    if not ingredients:
        return 0.0
    onto = onto or load_default()
    return sum(1 for x in ingredients if onto.resolve(x)[1]) / len(ingredients)
