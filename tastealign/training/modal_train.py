"""Every paid GPU/CPU run for TasteAlign goes through this file, one run card at a time.

Launch (Pavin only, from the repo root):
    modal run --detach training/modal_train.py::run_card --card runs/RC-01.yaml

Free check that starts nothing on Modal (validates the card, prints the exact command):
    python training/modal_train.py --card runs/RC-01.yaml
`modal run ... --dry-run` starts no GPU but still creates the app and pulls the images.

Before the first launch, both secrets must exist, because Modal resolves every function's
secrets when the app starts (see README: `modal secret create huggingface-secret ...` and
`modal secret create teacher-secret ...`).

Paths in a card are relative to the repo root. Inside the container the repo sits at
/workspace/tastealign (next to Halo's own code in /workspace), and the Modal volume `halo-runs`
is mounted at /mnt/halo with logs/, data/, checkpoints/, results/ under it.

Based on Halo's human-docs/modal.md (Halo 1.3.0, Hopper image for H100/H200).
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IN_CONTAINER = "/workspace/tastealign"
VOLUME_ROOT = "/mnt/halo"
HALO_IMAGE = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
VLLM_IMAGE = "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0"  # Halo's human-docs/modal.md

# The smoke test is Halo's own example, cut to 5 steps. It checks GPU, image, model download
# and the training loop, and needs no data or keys of ours.
SMOKE_CMD = (
    "halo launch sft examples/sft/qwen3/qwen3-4b-ultrachat-lora.yaml "
    "--max_steps=5 --save_strategy=no --eval_strategy=no --report_to=none"
)

# What each card kind may pass in `args`. Anything else is refused before launch.
KIND_ARGS = {
    "smoke": set(),
    "datagen": {"config", "out", "seed"},
    "train": {"stage", "config", "run_name", "extra"},
    "merge": {"adapter_dir", "output_dir"},
    "module": {"name", "args"},
    "module_vllm": {"name", "args"},  # same, in Halo's vLLM image (general check, fast eval)
    "reproduce": {"run_name"},   # optional; checkpoints go to <volume>/checkpoints/reproduce-<run_name>
}
REQUIRED_CARD_FIELDS = ("id", "title", "owner", "kind", "max_minutes", "estimate")
H100_PER_HOUR = 3.95  # Modal list price, USD


def in_repo(path: str) -> str:
    """Map a repo-relative path from a card to its path inside the container."""
    if path.startswith("/") or path.startswith("examples/"):
        return path  # absolute (e.g. /mnt/halo/...) or one of Halo's shipped examples
    return f"{IN_CONTAINER}/{path}"


def reproduce_command(run_name: str, volume_root: str = VOLUME_ROOT, workspace: str = "/workspace",
                      repo: str = IN_CONTAINER) -> str:
    """Shell command for a `reproduce` card: link <workspace>/checkpoints to <volume>/checkpoints/reproduce-<run_name>, then run
    reproduce.sh. Refuses a folder that already holds files, so an old checkpoint is never resumed or picked as the newest.
    Wrapped in `bash -c` because _sh puts `timeout` in front, and timeout takes one command."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", run_name):
        raise ValueError(f"run_name {run_name!r}: only letters, digits, dot, dash and underscore")
    d = f"{volume_root}/checkpoints/reproduce-{run_name}"
    script = (f'D={d}; if [ -n "$(ls -A "$D" 2>/dev/null)" ]; then '
              f'echo "reproduce: $D is not empty; use a new run_name" >&2; exit 2; fi; '
              f'mkdir -p "$D" && rm -rf {workspace}/checkpoints && ln -s "$D" {workspace}/checkpoints && '
              f'bash {repo}/training/reproduce.sh')
    return f"bash -c {shlex.quote(script)}"


def build_command(kind: str, args: dict) -> tuple[str, str]:
    """Return (shell command, working directory) for a card. Pure function: also used by --dry-run."""
    if kind == "smoke":
        return SMOKE_CMD, "/workspace"
    if kind == "datagen":
        return (f"python -m tastealign.datagen.generate --config {shlex.quote(in_repo(args['config']))} "
                f"--seed {int(args.get('seed', 2026))} --out {VOLUME_ROOT}/data/{shlex.quote(args['out'])}",
                IN_CONTAINER)
    if kind == "train":
        stage = args["stage"]
        if stage not in {"sft", "smpo", "dpo", "preference/smpo", "preference/dpo"}:
            raise ValueError(f"unknown training stage {stage!r}")
        return (f"halo launch {stage} {shlex.quote(in_repo(args['config']))} "
                f"--output_dir={VOLUME_ROOT}/checkpoints/{shlex.quote(args['run_name'])} {args.get('extra', '')}".strip(),
                "/workspace")
    if kind == "merge":
        return (f"halo run merge-peft-adapters --adapter_dir {shlex.quote(args['adapter_dir'])} "
                f"--output_dir {shlex.quote(args['output_dir'])}", "/workspace")
    if kind in ("module", "module_vllm"):
        name = args["name"]
        if not name.startswith("tastealign."):
            raise ValueError("run cards may only call tastealign.* modules")
        cmd = f"python -m {name} {args.get('args', '')}".strip()
        if kind == "module_vllm":
            # Keep the vLLM image's own PYTHONPATH first (it loads Halo's vLLM patches), then add our repo.
            # `env` is needed because _sh puts `timeout` in front, and timeout can't take VAR=value.
            cmd = f'env PYTHONPATH="$PYTHONPATH:{IN_CONTAINER}" {cmd}'
        return cmd, IN_CONTAINER
    if kind == "reproduce":
        # Run from Halo's root (/workspace), as the judges do from the halo-private root: `halo launch`
        # always runs from the Halo root, and `halo run merge-peft-adapters` resolves paths from the cwd.
        # reproduce.sh writes to the relative path checkpoints/..., which would sit on the container's own disk and be
        # lost when it ends, so /workspace/checkpoints is linked to a fresh folder on the volume first.
        return reproduce_command(args.get("run_name", "reproduce")), "/workspace"
    raise ValueError(f"unknown card kind {kind!r}")


_SKIP_DIRS = {".git", ".venv", "runs_out", "handoff", "checkpoints", "trajectories", "__pycache__",
              ".pytest_cache"}


def _ignore(path: Path) -> bool:
    """Ignore predicate for Modal's add_local_dir: True = leave the file out of the container.

    Modal 1.7 calls it with paths relative to the copied directory (it also accepts absolute ones).
    Keeps code, configs and data/eval/ (small, committed); skips big or private things.
    """
    p = Path(path)
    rel = p.relative_to(REPO_ROOT) if p.is_absolute() and p.is_relative_to(REPO_ROOT) else p
    parts = rel.parts
    if not parts:
        return False
    if parts[0] == "data" and len(parts) > 1 and parts[1] != "eval":
        return True
    if rel.name == ".env" or (rel.name.startswith(".env.") and rel.name != ".env.example"):
        return True
    return any(x in _SKIP_DIRS for x in parts) or rel.suffix == ".safetensors"


def load_card(path: str) -> dict:
    import yaml

    card = yaml.safe_load(Path(path).read_text())
    missing = [f for f in REQUIRED_CARD_FIELDS if f not in card]
    if missing:
        raise SystemExit(f"{path}: missing fields {missing}")
    kind = card["kind"]
    if kind not in KIND_ARGS:
        raise SystemExit(f"{path}: kind must be one of {sorted(KIND_ARGS)}")
    args = card.get("args") or {}
    extra = set(args) - KIND_ARGS[kind]
    if extra:
        raise SystemExit(f"{path}: args {sorted(extra)} not allowed for kind {kind}")
    if not 1 <= int(card["max_minutes"]) <= 480:
        raise SystemExit(f"{path}: max_minutes must be 1..480")
    card["args"] = args
    return card


def describe(card: dict) -> str:
    cmd, cwd = build_command(card["kind"], card["args"])
    worst = int(card["max_minutes"]) / 60 * H100_PER_HOUR
    gpu = "CPU only" if card["kind"] == "datagen" else "1x H100"
    return (f"{card['id']} | {card['title']} | owner {card['owner']} | tag {card.get('release_tag', '-')}\n"
            f"  estimate: {card['estimate']} | hard stop after {card['max_minutes']} min "
            f"({gpu}, worst case about ${worst:.2f} of GPU time)\n"
            f"  runs: (cd {cwd} && {cmd})")


# ---------------------------------------------------------------------------------------------
# Modal part. Only imported when modal is installed, so the free checks above work without it.
# ---------------------------------------------------------------------------------------------
try:
    import modal
except ImportError:  # plain `python training/modal_train.py --card ...`
    modal = None

if modal is not None:
    app = modal.App("tastealign")
    image = (
        modal.Image.from_registry(HALO_IMAGE)
        .entrypoint([])
        # Needed only on Modal's legacy image builder; harmless on the new one (Halo's modal.md).
        .run_commands("pip install --upgrade 'typing_extensions>=4.14' 'aiohttp>=3.12'")
        .env({
            "PYTHONPATH": f"/workspace:{IN_CONTAINER}",
            "CUDA_DEVICE_MAX_CONNECTIONS": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
            "HF_HOME": f"{VOLUME_ROOT}/hf",
            "HF_DATASETS_CACHE": f"{VOLUME_ROOT}/hf/datasets",
            "TMPDIR": f"{VOLUME_ROOT}/tmp",
            "HALO_DATA_ROOT": VOLUME_ROOT,
        })
        .add_local_dir(REPO_ROOT, IN_CONTAINER, ignore=_ignore)
    )
    # CPU image for data generation: the teacher model runs at Nebius, so no GPU is paid for.
    gen_image = (
        modal.Image.debian_slim(python_version="3.11")
        .pip_install("pydantic", "openai", "tqdm", "orjson", "pyyaml")
        .env({"PYTHONPATH": IN_CONTAINER})
        .add_local_dir(REPO_ROOT, IN_CONTAINER, ignore=_ignore)
    )
    vol = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)
    def _sh(cmd: str, cwd: str, card_id: str, max_minutes: int) -> int:
        """Run cmd with a hard time limit and append everything to /mnt/halo/logs/<card>.log."""
        for d in ("hf/datasets", "tmp", "checkpoints", "data", "results", "logs"):
            os.makedirs(f"{VOLUME_ROOT}/{d}", exist_ok=True)
        log = f"{VOLUME_ROOT}/logs/{card_id}.log"
        full = (f"set -o pipefail; {{ nvidia-smi --query-gpu=name,memory.total --format=csv || true; "
                f"timeout -k 60 {max_minutes}m {cmd}; }} 2>&1 | tee -a {log}")
        print("+", full, flush=True)
        rc = subprocess.run(["bash", "-c", full], cwd=cwd).returncode
        with open(log, "a") as f:
            f.write(f"\n[{card_id}] exit code {rc}\n")
        vol.commit()
        return rc  # 124 = stopped by max_minutes

    _gpu = dict(image=image, gpu="H100", volumes={VOLUME_ROOT: vol}, timeout=8 * 3600)
    _hf = [modal.Secret.from_name("huggingface-secret")]

    # The smoke test asks for no secrets, so it runs before any Modal secret exists.
    @app.function(**_gpu)
    def smoke(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("smoke", args), card_id, max_minutes)

    @app.function(image=gen_image, volumes={VOLUME_ROOT: vol}, timeout=8 * 3600,
                  secrets=[modal.Secret.from_name("teacher-secret")])
    def datagen(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("datagen", args), card_id, max_minutes)

    @app.function(**_gpu, secrets=_hf)
    def train(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("train", args), card_id, max_minutes)

    @app.function(**_gpu, secrets=_hf)
    def merge(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("merge", args), card_id, max_minutes)

    @app.function(**_gpu, secrets=_hf)
    def module(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("module", args), card_id, max_minutes)

    @app.function(**_gpu, secrets=_hf)
    def reproduce(card_id: str, max_minutes: int, args: dict) -> int:
        return _sh(*build_command("reproduce", args), card_id, max_minutes)

    KINDS = {"smoke": smoke, "datagen": datagen, "train": train, "merge": merge,
             "module": module, "reproduce": reproduce}

    @app.local_entrypoint()
    def run_card(card: str, dry_run: bool = False) -> None:
        c = load_card(card)
        print(describe(c))
        if c["kind"] not in KINDS:
            raise SystemExit(f"kind {c['kind']} runs from training/modal_vllm.py::run_card, not from this file")
        if dry_run:
            print("dry run: nothing launched")
            return
        rc = KINDS[c["kind"]].remote(card_id=c["id"], max_minutes=int(c["max_minutes"]), args=c["args"])
        note = "  (stopped by max_minutes)" if rc == 124 else ""
        print(f"{c['id']} finished, exit code {rc}{note}")
        print(f"log: modal volume get halo-runs /logs/{c['id']}.log runs_out/{c['id']}/ --force")
        if rc != 0:
            raise SystemExit(rc)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Validate a run card and print what it would run (free).")
    p.add_argument("--card", required=True)
    a = p.parse_args()
    print(describe(load_card(a.card)))
    sys.exit(0)
