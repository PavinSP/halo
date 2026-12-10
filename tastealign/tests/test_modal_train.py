"""Free checks for training/modal_train.py: card parsing, commands and the upload filter. Nothing touches Modal."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("modal_train", REPO / "training" / "modal_train.py")
mt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mt)


@pytest.mark.parametrize("card", sorted((REPO / "runs").glob("*.yaml")))
def test_every_card_validates(card):
    pytest.importorskip("yaml")
    assert mt.describe(mt.load_card(str(card)))


@pytest.mark.skipif(sys.platform == "win32", reason="runs the command in a Linux shell, as inside the container")
def test_module_vllm_uses_env_so_timeout_can_run_it():
    cmd, cwd = mt.build_command("module_vllm", {"name": "tastealign.eval.general_check", "args": "--x 1"})
    assert cmd.startswith('env PYTHONPATH="$PYTHONPATH:/workspace/tastealign" python -m tastealign.eval.general_check')
    assert cwd == "/workspace/tastealign"
    # the same shape _sh builds: timeout must be able to exec the command
    out = subprocess.run(["bash", "-c", f'PYTHONPATH=/img; {cmd.replace("python -m", "echo")}'],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "tastealign.eval.general_check --x 1" in out.stdout


def test_module_refuses_other_modules():
    with pytest.raises(ValueError):
        mt.build_command("module", {"name": "os"})


def test_reproduce_runs_from_halo_root_and_keeps_checkpoints_on_the_volume():
    cmd, cwd = mt.build_command("reproduce", {})
    assert cwd == "/workspace"
    assert cmd.startswith("bash -c ") and "/workspace/tastealign/training/reproduce.sh" in cmd
    assert "/mnt/halo/checkpoints/reproduce-reproduce" in cmd and "ln -s" in cmd


def test_reproduce_run_name_is_validated():
    with pytest.raises(ValueError):
        mt.build_command("reproduce", {"run_name": "a b; rm -rf /"})


@pytest.mark.skipif(sys.platform == "win32", reason="runs the Linux shell snippet of the Modal container: symlinks and bash paths")
def test_reproduce_links_checkpoints_to_the_volume_and_refuses_a_used_folder(tmp_path):
    import subprocess
    vol, ws, repo = tmp_path / "vol", tmp_path / "ws", tmp_path / "repo"
    (repo / "training").mkdir(parents=True); ws.mkdir()
    (repo / "training" / "reproduce.sh").write_text("mkdir -p checkpoints/tastealign-sft/checkpoint-1\n")
    cmd = mt.reproduce_command("t1", str(vol), str(ws), str(repo))
    run = lambda: subprocess.run(cmd, shell=True, cwd=ws, capture_output=True, text=True)
    first = run()
    assert first.returncode == 0, first.stderr
    assert (vol / "checkpoints" / "reproduce-t1" / "tastealign-sft" / "checkpoint-1").is_dir()   # it landed on the volume
    second = run()
    assert second.returncode == 2 and "not empty" in second.stderr                                # no resume of an old run


def test_train_maps_repo_relative_config():
    cmd, cwd = mt.build_command("train", {"stage": "sft", "config": "configs/sft.yaml", "run_name": "sft-001"})
    assert "halo launch sft /workspace/tastealign/configs/sft.yaml --output_dir=/mnt/halo/checkpoints/sft-001" in cmd
    assert cwd == "/workspace"


@pytest.mark.parametrize("rel,ignored", [
    ("tastealign/eval/run.py", False),
    ("configs/sft.yaml", False),
    ("data/eval/gold.jsonl", False),
    ("data/eval", False),
    ("data/raw/v1.jsonl", True),
    ("data/raw", True),
    (".env", True),
    (".env.local", True),
    (".env.example", False),
    (".git/config", True),
    ("runs_out/RC-01/x.log", True),
    ("tastealign/__pycache__/a.pyc", True),
    ("model.safetensors", True),
])
def test_ignore_relative_and_absolute(rel, ignored):
    # Modal 1.7 passes paths relative to the copied directory; absolute ones must give the same answer.
    assert mt._ignore(Path(rel)) is ignored
    assert mt._ignore(REPO / rel) is ignored


def test_free_check_cli():
    pytest.importorskip("yaml")
    out = subprocess.run([sys.executable, str(REPO / "training" / "modal_train.py"), "--card", "runs/RC-01.yaml"],
                         cwd=REPO, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "halo launch sft examples/sft/qwen3/qwen3-4b-ultrachat-lora.yaml" in out.stdout
