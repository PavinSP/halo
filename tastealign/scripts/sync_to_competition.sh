#!/usr/bin/env bash
# Pavin only, on his laptop, in an integration window (13:00 / 21:30 CET).
# Mirrors one tagged tastealign-uni release into halo-private/tastealign/, runs the checks,
# and PRINTS the commit/push commands. It never commits or pushes by itself.
#
# usage: scripts/sync_to_competition.sh release-YYYYMMDD-HHMM
# env:   HALO_PRIVATE  (default: halo-private next to this repo, e.g. ~/Desktop/Halo/halo-private)
#        PYTHON        (default python3; needs pytest, pydantic, pyyaml)
set -euo pipefail

die()  { echo "ERROR: $*" >&2; exit 1; }
warn() { echo "WARNING: $*" >&2; }

tag="${1:-}"
[ -n "$tag" ] || die "usage: $0 <release-tag>"

UNI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HALO_PRIVATE="${HALO_PRIVATE:-$(dirname "$UNI")/halo-private}"
DEST="$HALO_PRIVATE/tastealign"
PYTHON="${PYTHON:-python3}"
MAX_BYTES=10000000   # no file > 10 MB

# 1. the tag must exist in tastealign-uni
if [ -n "$(git -C "$UNI" remote)" ]; then
  git -C "$UNI" fetch --tags --quiet || warn "git fetch --tags failed; using local tags"
fi
git -C "$UNI" rev-parse -q --verify "refs/tags/$tag^{commit}" >/dev/null \
  || die "tag '$tag' not found in $UNI (git tag -l 'release-*')"

[ -d "$HALO_PRIVATE/.git" ] || die "$HALO_PRIVATE is not a git checkout (set HALO_PRIVATE)"
branch="$(git -C "$HALO_PRIVATE" branch --show-current)"
[ "$branch" = "work" ] || die "halo-private is on '$branch', expected 'work'"

# 2. export exactly the tagged tree (no .git, no untracked files)
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git -C "$UNI" archive --format=tar "$tag" | tar -x -C "$tmp"

# 3. mirror into halo-private/tastealign/
mkdir -p "$DEST"
# The archive holds only tracked files, so data/ is just data/eval/ (gold set, FROZEN.sha256), which the
# judges' eval needs: never exclude it here.
# docs/plan, docs/handoff and .github are internal to the team repo and are not part of the submission.
rsync -a --delete --delete-excluded --exclude '.git' --exclude '.env' \
  --exclude '/docs/plan' --exclude '/docs/handoff' --exclude '/.github' "$tmp"/ "$DEST"/
[ ! -d "$tmp/data/eval" ] || [ -d "$DEST/data/eval" ] || die "data/eval/ did not reach $DEST"
echo "synced $tag -> $DEST"

# 4. tests must pass in the competition checkout too
(cd "$DEST" && "$PYTHON" -m pytest -q) || die "pytest failed in $DEST"

# 5. secrets
if command -v trufflehog >/dev/null 2>&1; then
  trufflehog filesystem --no-update --fail "$DEST" || die "trufflehog reported possible secrets in $DEST"
else
  warn "trufflehog not installed (brew install trufflehog): secret scan SKIPPED"
fi

# 6. size, symlinks, nested git
big="$(find "$DEST" -type f -size +"${MAX_BYTES}"c)"
[ -z "$big" ] || die "files over 10 MB:"$'\n'"$big"
links="$(find "$DEST" -type l)"
[ -z "$links" ] || die "symlinks are not allowed:"$'\n'"$links"
nested="$(find "$DEST" -mindepth 1 -name .git)"
[ -z "$nested" ] || die "nested .git found:"$'\n'"$nested"

# 7. show the result and print (not run) the commands
echo
echo "== git -C $HALO_PRIVATE status --short"
git -C "$HALO_PRIVATE" status --short
echo
echo "Commit identity: $(git -C "$HALO_PRIVATE" config user.name) <$(git -C "$HALO_PRIVATE" config user.email)>"
echo "(must be you. No Co-authored-by trailers.)"
echo
echo "Review the diff, then run:"
echo "  cd $HALO_PRIVATE"
echo "  git add tastealign"
echo "  git commit -m \"Sync tastealign $tag\""
echo "  git push origin work"
