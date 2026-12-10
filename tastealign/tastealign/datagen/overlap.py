"""Eval-template overlap filter (plan 02, section 6: "no eval template sentence appears in training").

It is a FILTER on finished data only. The template list is never put into a teacher prompt.

A training/validation record overlaps when one of its USER messages
  - equals a whole eval-template message (3+ words, after lower-casing and removing punctuation), or
  - is a short message (MIN_SHORT+ words) that sits entirely inside the fixed text of a template message
    ("my sister is visiting next month" inside "anyway my sister is visiting next month"), or
  - shares a run of MIN_WORDS consecutive words with the fixed text of a template message
    (the text around the {slots}; slot values themselves are short phrases and are not compared).
A shorter shared run is deliberately fine: openers like "hey, just so you know" are ordinary speech, and on the pilot
a 5-6 word limit would have dropped 5 of 199 records for the opener alone.

    python -m tastealign.datagen.overlap --templates tastealign/eval/templates --data raw/v1
    python -m tastealign.datagen.overlap --templates tastealign/eval/templates --data raw/v1 --out raw/v1_clean

Without --out it only reports. With --out it writes the files again without the overlapping records and prints the
per-family counts to top up. Exit code 0 = no overlap, 1 = overlap found.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

MIN_WORDS = 7
MIN_SHORT = 4
_SLOT = re.compile(r"\{\w+\}")
_NON_WORD = re.compile(r"[^\w']+", re.UNICODE)


def words(text: str) -> list[str]:
    return [w for w in _NON_WORD.sub(" ", text.lower()).split() if w]


def _grams(ws: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


class TemplateIndex:
    """Fixed text of every eval-template message: whole messages (without slots) and their word n-grams."""

    def __init__(self, messages: list[str], min_words: int = MIN_WORDS):
        self.n = min_words
        self.whole: set[tuple[str, ...]] = set()
        self.grams: dict[tuple[str, ...], str] = {}          # n-gram -> the template message it came from
        self.frags: list[tuple[str, str]] = []                # (" fixed text ", template message), words joined by spaces
        for msg in messages:
            if not _SLOT.search(msg):
                ws = words(msg)
                if len(ws) >= 3:
                    self.whole.add(tuple(ws))
            for frag in _SLOT.split(msg):                     # n-grams never run across a slot
                fw = words(frag)
                if len(fw) >= MIN_SHORT:
                    self.frags.append((" " + " ".join(fw) + " ", msg))
                for g in _grams(fw, self.n):
                    self.grams.setdefault(g, msg)

    def match(self, text: str) -> str | None:
        """The template message that `text` overlaps with, or None."""
        ws = words(text)
        if tuple(ws) in self.whole:
            return " ".join(ws)
        for g in _grams(ws, self.n):
            if g in self.grams:
                return self.grams[g]
        if len(ws) >= MIN_SHORT:                              # a short message copied out of a template message
            joined = " " + " ".join(ws) + " "
            for frag, msg in self.frags:
                if joined in frag:
                    return msg
        return None


def load_template_messages(folder: Path) -> list[str]:
    msgs: list[str] = []
    for f in sorted(folder.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                msgs += [t for t in json.loads(line).get("turns", []) if isinstance(t, str)]
    return msgs


def user_messages(record: dict) -> list[str]:
    return [m["content"] for m in record["messages"] if m.get("role") == "user"]


def find_overlaps(records: list[dict], index: TemplateIndex) -> dict[str, list[tuple[str, str]]]:
    """record id -> [(user message, template message), ...] for the records that overlap."""
    out: dict[str, list[tuple[str, str]]] = {}
    for r in records:
        hits = [(u, t) for u in user_messages(r) if (t := index.match(u))]
        if hits:
            out[r["id"]] = hits
    return out


def _read(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", required=True, type=Path, help="folder with the eval templates (*.jsonl)")
    ap.add_argument("--data", required=True, type=Path, help="folder with master_train.jsonl / master_val.jsonl")
    ap.add_argument("--out", type=Path, help="write the data again without overlapping records")
    ap.add_argument("--min-words", type=int, default=MIN_WORDS)
    a = ap.parse_args(argv)

    index = TemplateIndex(load_template_messages(a.templates), a.min_words)
    if not index.whole and not index.grams:
        raise SystemExit(f"no template messages found in {a.templates}")
    n_hits, dropped = 0, Counter()
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
    for f in sorted(a.data.glob("master_*.jsonl")):
        recs = _read(f)
        hits = find_overlaps(recs, index)
        n_hits += len(hits)
        print(f"{f.name}: {len(recs)} records, {len(hits)} overlap")
        for rid, pairs in hits.items():
            dropped[rid.split("-")[0]] += 1
            for u, t in pairs[:2]:
                print(f"  {rid}\n    user:     {u[:110]}\n    template: {t[:110]}")
        if a.out:
            keep = [r for r in recs if r["id"] not in hits]
            (a.out / f.name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    if dropped:
        print("dropped per family (top these up):", dict(sorted(dropped.items())))
    return 1 if n_hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
