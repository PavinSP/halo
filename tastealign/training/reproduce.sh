#!/usr/bin/env bash
# training/reproduce.sh: the value of finetune.command in submission.yaml.
# Turns Qwen/Qwen3-4B-Instruct-2507 into TasteAlign-Qwen3-4B: LoRA SFT -> merge.
# Runs inside the public Halo image (hopper-1.3.0) on 1 GPU. Seed 42.
# The submitted model is the SFT model: an SMPO stage on top of it (configs/smpo.yaml, run card RC-12) scored lower on the
# validation set (pass 0.499 against 0.536), so it is an ablation in the writeup and not part of this script.
# Needs only public models and data (no tokens). Run it from the Halo root; from the halo-private root it is
#     bash tastealign/training/reproduce.sh
# `halo launch` always runs from the Halo root and `halo run merge-peft-adapters` resolves paths from the cwd,
# so this script never changes directory. Paths to our own files come from the script's location.
#
# Optional pin (default: the newest checkpoint; Halo saves checkpoint-<step>):
#     SFT_CHECKPOINT=checkpoints/tastealign-sft/checkpoint-200
# Use it if the final checkpoint was chosen on validation loss and is not the last one.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # the tastealign-uni root (halo-private/tastealign)
export PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}"

SFT_DIR=checkpoints/tastealign-sft
FINAL=checkpoints/TasteAlign-Qwen3-4B

latest() {   # newest checkpoint-<step> in $1, or a clear error
  local d
  d="$(ls -d "$1"/checkpoint-* 2>/dev/null | sort -V | tail -1)"
  [ -n "$d" ] || { echo "reproduce.sh: no checkpoint-* in $1 (did the training stage fail?)" >&2; exit 1; }
  echo "$d"
}

echo "[1/2] SFT (configs/sft.yaml)"
halo launch sft "$REPO/configs/sft.yaml"

echo "[2/2] merge the SFT adapter"
sft_ckpt="${SFT_CHECKPOINT:-}"
[ -n "$sft_ckpt" ] || sft_ckpt="$(latest "$SFT_DIR")"     # an assignment, so a failure here stops the script (set -e)
halo run merge-peft-adapters --adapter_dir "$sft_ckpt" --output_dir "$FINAL"

echo "done: $FINAL"
