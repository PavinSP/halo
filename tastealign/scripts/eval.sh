#!/usr/bin/env bash
# The one eval command for judges and for us. Works from any folder: the halo-private root
# (where this repo is mirrored under tastealign/), the tastealign-uni root, or a container.
# Usage: bash tastealign/scripts/eval.sh --model <hf repo id> --split test --seeds 0 1 2
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}"
exec python -m tastealign.eval.run "$@"
