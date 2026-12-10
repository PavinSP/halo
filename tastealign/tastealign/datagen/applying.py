"""The system prompt and the exact "Applying (for ...)" line used in the TRAINING DATA.

The scorer-facing contract lives in tastealign/response_format.py (owner: evaluation owner). SYSTEM_FORMAT is imported from there, so the
system message of every training record is exactly the one used at eval. It is format only on purpose (decided 2026-12-08): the model
must learn the rules (own preferences only, no expired ones, no invented ones) from the training data, not from the prompt.
"""
from __future__ import annotations


import re

from tastealign.schema import GoldState
from tastealign.datagen.constraints import label
from tastealign.response_format import SYSTEM_FORMAT  # noqa: F401  (re-exported for generate.py and the tests)

def who_label(for_whom: str) -> str:
    """'self' -> 'you', 'friend:Arjun' -> 'Arjun', 'self+friend:Arjun' -> 'you + Arjun'."""
    names = ["you" if o == "self" else o.split(":", 1)[-1] for o in for_whom.split("+")]
    return " + ".join(names)


def format_applying(gold: GoldState) -> str:
    items = [label(c) for c in gold.hard + gold.soft]
    return f"Applying (for {who_label(gold.for_whom)}): " + ("; ".join(items) if items else "none")


_APPLYING = re.compile(r"^Applying \(for (?P<who>[^)]*)\):\s*(?P<items>.*)$", re.M)


def parse_applying(text: str) -> tuple[str, list[str]] | None:
    """Return (who, [constraints]) from the first Applying line, or None if the format is violated."""
    m = _APPLYING.search(text)
    if not m:
        return None
    items = [] if m["items"].strip() == "none" else [x.strip() for x in m["items"].split(";") if x.strip()]
    return m["who"].strip(), items
