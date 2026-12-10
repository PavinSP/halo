#!/usr/bin/env bash
# Assemble the Hugging Face Space folder: space/ + the tastealign package (for the system prompt and the rule check)
# + writeup.md (writeup/*.md in order) + optional results.md and platforms_used.md. It PRINTS the upload command and
# uploads nothing.
#
# usage: scripts/build_space.sh <out-dir> [results.md] [platforms_used.md]
set -euo pipefail
die() { echo "ERROR: $*" >&2; exit 1; }
out="${1:-}"; [ -n "$out" ] || die "usage: $0 <out-dir> [results.md] [platforms_used.md]"
UNI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ ! -e "$out" ] || [ -z "$(ls -A "$out")" ] || die "$out exists and is not empty"
mkdir -p "$out"
cp "$UNI"/space/app.py "$UNI"/space/checks.py "$UNI"/space/requirements.txt "$UNI"/space/README.md "$UNI"/space/reproduce.md "$out"/
rsync -a --exclude '__pycache__' --exclude 'datagen/prompts' "$UNI/tastealign/" "$out/tastealign/"
ls "$UNI"/writeup/*.md >/dev/null 2>&1 && for f in "$UNI"/writeup/*.md; do cat "$f"; echo; done > "$out/writeup.md"
[ -z "${2:-}" ] || cp "$2" "$out/results.md"
[ -z "${3:-}" ] || cp "$3" "$out/platforms_used.md"
grep -rIlE "hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}" "$out" && die "something that looks like a key is in $out" || true
echo "built $out ($(du -sh "$out" | cut -f1))"
echo "Review it, then (Pavin): hf upload <org>/TasteAlign $out . --repo-type space"
