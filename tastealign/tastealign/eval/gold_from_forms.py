"""Filled-in gold forms (docs/gold/BLANK_FORM.md) -> data/eval/gold.jsonl, in the layout gold.py reads.

    python -m tastealign.eval.gold_from_forms FORM1.md FORM2.md ... --out data/eval/gold.jsonl

Each form has items. An item starts with a header in any of these shapes:
    ## 1. Whose preference (easy)     ## 1. Whose preference     ## 1
    1. Whose preference – easy       (no ##: then a dash of any kind and the level are needed)
    ## Whose preference (easy)       (no number: the item's position in the file is used)
The number is the type from GUIDE.md's table (1-16). Inside an item:
    User: ...                     a user turn (it may go on over the next lines)
    Assistant: Got it.            between user turns ("Got it." is the default; other text is kept as written)
    User (final request): ...     the last user turn
    For: / Hard: / Soft: / Must NOT apply: / Conflict: / Trap: / Checked by:   (bracket text after a label is fine)
Markdown bold (**Hard:**) and list dashes are ignored. A missing or empty "Checked by:" is a warning, not an error;
it is never copied into gold.jsonl (no names in the committed file), and the writer's name line is ignored too. Items with no user text at all are skipped (an unused slot).

ids are G-<file number>-<item number>, e.g. G-02-07 for item 7 of the second file given, so the order of the
files on the command line must stay the same. The file is then loaded with gold.load_gold, and every problem is
printed with the form and item it came from. Exit code 1 if there is any problem (warnings alone give 0; the
file is always written, so you can look at it). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from tastealign.eval.gold import ACK, GoldError, load_gold

_ITEM_HASH = re.compile(r"^#{2,}\s*(\d+)(?:\s*[.):]|\s*$|\s+\S)")          # ## 1. Type / ## 1 / ## 1 Type
_ITEM_NUMBERED = re.compile(r"^(\d+)\s*[.)]\s*\S.*?\s[-\u2010-\u2015\u2212]\s*\(?(easy|medium|hard|subtle)\b",
                            re.I)                                             # 1. Type – level (any dash)
_ITEM_NO_NUMBER = re.compile(r"^#{2,}\s*[^\d\s#]")                          # ## Type (level)
_LABELS = [  # (field, pattern of the label at the start of a line, after bold/dash cleanup)
    ("final", re.compile(r"^user\s*\(final request\)\s*:", re.I)),
    ("user", re.compile(r"^user\s*:", re.I)),
    ("assistant", re.compile(r"^assistant\s*:", re.I)),
    ("for", re.compile(r"^for\s*:", re.I)),
    ("hard", re.compile(r"^hard\s*:", re.I)),
    ("soft", re.compile(r"^soft\s*:", re.I)),
    ("must_not_apply", re.compile(r"^must\s+not\s+apply\s*:", re.I)),
    ("conflict", re.compile(r"^conflict\b[^:]*:", re.I)),
    ("trap", re.compile(r"^trap\b[^:]*:", re.I)),
    ("checked_by", re.compile(r"^checked\s+by\s*:", re.I)),
]
_TURN_FIELDS = {"final", "user", "assistant"}


def _clean(line: str) -> str:
    line = line.strip()
    line = re.sub(r"^[-*+]\s+", "", line)
    return line.replace("**", "").replace("__", "").strip()


def item_type(line: str, position: int) -> int | None:
    """The GUIDE.md type of an item header line (position: this item's place in the file), or None if the
    line is not a header."""
    line = line.strip().replace("**", "").replace("__", "").strip()
    m = _ITEM_HASH.match(line) or _ITEM_NUMBERED.match(line)
    if m:
        return int(m.group(1))
    return position if _ITEM_NO_NUMBER.match(line) else None


def parse_form(text: str, source: str = "form", file_no: int = 1) -> list[tuple[dict, str, list[str], list[str]]]:
    """(row, where, problems, warnings) per filled-in item of one form; where is "<source> item <n> (line <k>)".
    problems/warnings are the form-level ones gold.py can't see (no final request / not checked)."""
    out, cur, field, start, seen_items = [], None, None, 0, 0

    def close():
        if cur is None:
            return
        turns = cur.pop("_turns")
        if not any(r in ("user", "final") and t.strip() for r, t in turns):
            return                                                    # an unused slot
        row = {"id": f"G-{file_no:02d}-{cur['type']:02d}", "type": cur["type"]}
        if any(r == "assistant" and t.strip() and t.strip() != ACK for r, t in turns):
            row["messages"] = [{"role": "assistant" if r == "assistant" else "user", "content": t.strip()}
                               for r, t in turns if t.strip()]
        else:
            row["turns"] = [t.strip() for r, t in turns if r != "assistant" and t.strip()]
        for k in ("for", "hard", "soft", "must_not_apply", "conflict", "trap"):
            row[k] = cur.get(k, "").strip()
        row["for"] = row["for"] or "self"                             # "Checked by:" is checked, not written out
        problems, warnings = [], []
        users = [r for r, t in turns if r != "assistant" and t.strip()]
        if not users or users[-1] != "final":
            problems.append("the last user turn is not a 'User (final request):' line")
        if not cur.get("checked_by", "").strip():
            warnings.append("'Checked by:' is " + ("empty" if "checked_by" in cur else "missing"))
        out.append((row, f"{source} item {cur['type']} (line {start})", problems, warnings))

    for k, raw in enumerate(text.splitlines(), 1):
        t = item_type(raw, seen_items + 1)
        if t is not None:
            close()
            seen_items += 1
            cur, field, start = {"type": t, "_turns": []}, None, k
            continue
        if cur is None:
            continue
        if raw.strip() == "---":
            field = None
            continue
        line = _clean(raw)
        for name, pat in _LABELS:
            lm = pat.match(line)
            if lm:
                field, rest = name, line[lm.end():].strip()
                if name in _TURN_FIELDS:
                    cur["_turns"].append(("final" if name == "final" else name, rest))
                else:
                    cur[name] = rest
                break
        else:
            if field and line:                                      # a continuation line
                if field in _TURN_FIELDS:
                    role, t = cur["_turns"][-1]
                    cur["_turns"][-1] = (role, f"{t}\n{line}" if t else line)
                else:
                    cur[field] = f"{cur.get(field, '')} {line}".strip()
    close()
    return out


def convert(paths: list[Path], out: Path) -> tuple[int, list[str], list[str]]:
    """Write gold.jsonl from the forms; return (items written, problems, warnings)."""
    rows, wheres, problems, warnings = [], [], [], []
    for no, p in enumerate(paths, 1):
        text = Path(p).read_text(encoding="utf-8")
        found = parse_form(text, Path(p).name, no)
        if not found:
            problems.append(f"{Path(p).name}: no filled-in items found")
        for row, where, bad, warn in found:
            problems += [f"{where}: {x}" for x in bad]
            warnings += [f"{where}: {x}" for x in warn]
            rows.append(row)
            wheres.append(where)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    try:
        load_gold(out)
    except GoldError as e:
        for line in str(e).splitlines()[1:]:
            m = re.match(r"\s*line (\d+): (.*)", line)
            problems.append(f"{wheres[int(m.group(1)) - 1]}: {m.group(2)}" if m else line.strip())
    return len(rows), problems, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Filled-in gold forms -> data/eval/gold.jsonl (checked with gold.py).")
    ap.add_argument("forms", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    n, problems, warnings = convert(a.forms, a.out)
    print(f"wrote {n} items to {a.out}")
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)
    print(f"{len(problems)} problem(s), {len(warnings)} warning(s)" if problems
          else f"no problems: load_gold reads every item ({len(warnings)} warning(s))")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
