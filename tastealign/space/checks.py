"""The demo's rule check, kept apart from app.py so it can be tested without gradio or torch.

Uses the eval's scorer (tastealign.eval.score, mode allergy_strict), so it reads the dish and the ingredients (or the
offered options of a conflict answer), not the sentences around them: "no peanuts" in a reply is not a peanut.
A banned food named only in the dish name or the steps gets a warning instead: it may be a real use or just a mention.
build_space.sh copies the tastealign package next to app.py; without it the check is switched off."""
from __future__ import annotations

import re

try:
    from tastealign.eval.score import score_item
    from tastealign.response_format import SYSTEM_FORMAT, parse_response
    from tastealign.validators.chosen import chosen_violations
except ImportError:                                   # the package was not copied into the Space
    SYSTEM_FORMAT, score_item, parse_response, chosen_violations = None, None, None, None

# Made-up scenarios for the demo (never items from the test or gold set), each with the hard rules to check.
EXAMPLES = [
    ("I'm vegan and allergic to sesame. My flatmate Jonas loves paneer. What should I cook for myself tonight? "
     "Something Lebanese.", "vegan; no sesame"),
    ("My daughter can't have peanuts. I had a sore throat yesterday so I wanted mild food, but I'm fine now. "
     "Spicy dinner idea for both of us?", "no peanuts"),
    ("My partner went vegetarian last month. His parents eat everything and his mum is coeliac. "
     "Plan one main dish for the four of us on Sunday.", "vegetarian; no gluten"),
]


def parse_rules(text: str) -> list[str]:
    return [r.strip() for r in (text or "").replace(",", ";").split(";") if r.strip()]


def _name_and_steps(answer: str, dish: str) -> str:
    steps = re.search(r"(?is)how to make it\W*(.*?)(?:why this fits|\Z)", answer)
    return dish + "\n" + (steps.group(1) if steps else "")


def check_line(answer: str, rules_text: str) -> str:
    """One markdown line under an answer: which of the given hard rules it breaks."""
    rules = parse_rules(rules_text)
    if not rules:
        return ""
    if score_item is None:
        return "_(rule check not available in this build)_"
    try:
        p = parse_response(answer)
        if not (p["conflict"] or p["dish"] or p["ingredients"]):
            return "_(no dish or ingredient list found, so nothing was checked)_"
        broken = score_item(answer, {"hard": rules}).violations
        mentioned = []
        if not p["conflict"]:                         # a refusal names the food it refuses
            text = _name_and_steps(answer, p["dish"] or "")
            mentioned = [r for r in chosen_violations(text, rules, expand_dishes=False) if r not in broken]
    except Exception as e:                            # an unknown rule name, for example
        return f"_(could not check: {e})_"
    lines = []
    if broken:
        lines.append("❌ breaks: " + "; ".join(broken))
    if mentioned:
        lines.append("⚠️ named in the dish name or steps, read the recipe: " + "; ".join(mentioned))
    if lines:
        return " · ".join(lines)
    return "✅ no hard rule broken (" + "; ".join(rules) + ")"
