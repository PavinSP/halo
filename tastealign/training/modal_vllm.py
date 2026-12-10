"""Run cards of kind `module_vllm`: same as `module`, but in Halo's vLLM image.

Kept apart from modal_train.py so that a problem with this image cannot block training runs.
Tested on Modal 2026-12-08: the vLLM image has `python3` but no `python`, and Modal then fails with
"unable to determine the version of Python", so the image adds a `python` link. In the same image a server
for Qwen3-4B with --enable-auto-tool-choice --tool-call-parser hermes answered a chat and a tool call.
lm-eval is NOT in the image (a dry run says `pip install "lm-eval[vllm]"` resolves without replacing vLLM).

    modal run --detach training/modal_vllm.py::run_card --card runs/RC-xx.yaml
"""

import subprocess
import sys
from pathlib import Path

import modal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from modal_train import IN_CONTAINER, REPO_ROOT, VLLM_IMAGE, VOLUME_ROOT, _ignore, build_command, describe, load_card  # noqa: E402

app = modal.App("tastealign-vllm")
image = (
    modal.Image.from_registry(VLLM_IMAGE)
    .entrypoint([])
    .run_commands("ln -sf /usr/bin/python3 /usr/local/bin/python")  # the image has no `python`; Modal needs it
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .env({"VLLM_SERVER_DEV_MODE": "0"})
    .add_local_dir(REPO_ROOT, IN_CONTAINER, ignore=_ignore)
    .add_local_file(Path(__file__).resolve().parent / "modal_train.py", "/root/modal_train.py")
)
vol = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, gpu="H100", volumes={VOLUME_ROOT: vol}, timeout=8 * 3600,
              secrets=[modal.Secret.from_name("huggingface-secret")])
def module_vllm(card_id: str, max_minutes: int, args: dict) -> int:
    cmd, cwd = build_command("module_vllm", args)
    log = f"{VOLUME_ROOT}/logs/{card_id}.log"
    full = (f"set -o pipefail; mkdir -p {VOLUME_ROOT}/hf {VOLUME_ROOT}/tmp {VOLUME_ROOT}/logs; "
            f"export HF_HOME={VOLUME_ROOT}/hf TMPDIR={VOLUME_ROOT}/tmp; "
            f"timeout -k 60 {max_minutes}m {cmd} 2>&1 | tee -a {log}")
    rc = subprocess.run(["bash", "-c", full], cwd=cwd).returncode
    vol.commit()
    return rc


@app.local_entrypoint()
def run_card(card: str) -> None:
    c = load_card(card)
    if c["kind"] != "module_vllm":
        raise SystemExit("this file only runs kind module_vllm")
    print(describe(c))
    rc = module_vllm.remote(card_id=c["id"], max_minutes=int(c["max_minutes"]), args=c["args"])
    print(f"{c['id']} finished, exit code {rc}")
    if rc != 0:
        raise SystemExit(rc)
