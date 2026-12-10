"""training/reproduce.sh (finetune.command) with a stand-in `halo` on PATH: SFT then merge run in order, from the cwd, with the
newest SFT checkpoint; a pinned checkpoint wins; a stage that saved nothing stops the script."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "training" / "reproduce.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="bash script for the Linux Halo image")

FAKE_HALO = """#!/usr/bin/env bash
echo "halo $*" >> "$STUB_LOG"
[ "$FAKE_SAVE" = 1 ] || exit 0
case "$1 $2" in
  "launch sft")  mkdir -p checkpoints/tastealign-sft/checkpoint-100 checkpoints/tastealign-sft/checkpoint-1000 ;;
esac
"""


def _run(tmp_path, save=True, **env):
    bin_dir, work = tmp_path / "bin", tmp_path / "halo_root"
    bin_dir.mkdir(exist_ok=True); work.mkdir(exist_ok=True)
    (bin_dir / "halo").write_text(FAKE_HALO); (bin_dir / "halo").chmod(0o755)
    log = tmp_path / "calls.txt"; log.write_text("")
    e = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "STUB_LOG": str(log), "FAKE_SAVE": "1" if save else "0", **env}
    p = subprocess.run(["bash", str(SCRIPT)], cwd=work, env=e, capture_output=True, text=True)
    return p, log.read_text().splitlines()


def test_configs_it_names_exist():
    text = SCRIPT.read_text()
    assert "configs/sft.yaml" in text and (REPO / "configs/sft.yaml").is_file()


def test_stages_run_in_order_with_the_newest_checkpoint(tmp_path):
    p, calls = _run(tmp_path)
    assert p.returncode == 0, p.stderr
    assert calls == [
        f"halo launch sft {REPO}/configs/sft.yaml",
        "halo run merge-peft-adapters --adapter_dir checkpoints/tastealign-sft/checkpoint-1000 --output_dir checkpoints/TasteAlign-Qwen3-4B",
    ]


def test_a_pinned_checkpoint_wins(tmp_path):
    p, calls = _run(tmp_path, SFT_CHECKPOINT="checkpoints/tastealign-sft/checkpoint-100")
    assert p.returncode == 0, p.stderr
    assert "--adapter_dir checkpoints/tastealign-sft/checkpoint-100 " in calls[1]


def test_a_stage_without_a_checkpoint_stops_the_script(tmp_path):
    p, calls = _run(tmp_path, save=False)
    assert p.returncode == 1 and "no checkpoint-*" in p.stderr
    assert len(calls) == 1                     # SFT ran, nothing after it
