#!/usr/bin/env bash
# Download everything a run card lists under `returns` from the Modal volume.
# Usage: bash scripts/fetch_card.sh runs/RC-01.yaml
set -euo pipefail
card="$1"
py="${PYTHON:-python3}"
id=$("$py" -c "import yaml,sys; print(yaml.safe_load(open(sys.argv[1]))['id'])" "$card")
mkdir -p "runs_out/$id"
"$py" -c "import yaml,sys; [print(p) for p in yaml.safe_load(open(sys.argv[1])).get('returns') or []]" "$card" |
while read -r p; do
  modal volume get halo-runs "$p" "runs_out/$id/" --force </dev/null   # keep the path list on stdin for `read`
done
echo "fetched into runs_out/$id: put it in the card's share_to place"
