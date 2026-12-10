"""Repo layout checks: every subpackage imports, and no file in the repo is over 10 MB."""

import importlib
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MAX_BYTES = 10_000_000  # competition rule: no file > 10 MB

MODULES = [
    "tastealign",
    "tastealign.schema",
    "tastealign.vocab",
    "tastealign.response_format",
    "tastealign.knowledge",
    "tastealign.validators",
    "tastealign.datagen",
    "tastealign.quality",
    "tastealign.training",
    "tastealign.eval",
]

# Used only when git is unavailable (e.g. a plain copy of the repo). Mirrors .gitignore.
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "checkpoints",
             "runs_out", "trajectories", "wandb"}
SKIP_TOP = {"data", "handoff"}


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name):
    importlib.import_module(name)


def _repo_files():
    """Files that git would track: tracked + untracked-but-not-ignored. Falls back to a walk."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=REPO, capture_output=True, check=True,
        ).stdout
        return [REPO / p for p in out.decode().split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for root, dirs, names in os.walk(REPO):
            rel = Path(root).relative_to(REPO)
            dirs[:] = [d for d in dirs
                       if d not in SKIP_DIRS and not (rel == Path(".") and d in SKIP_TOP)]
            files += [Path(root) / n for n in names]
        return files


def test_no_file_over_10mb():
    files = _repo_files()
    assert files, "found no files: is the test running from the repo?"
    big = [f"{p.relative_to(REPO)} ({p.stat().st_size:,} bytes)"
           for p in files if p.is_file() and not p.is_symlink() and p.stat().st_size > MAX_BYTES]
    assert not big, "files over 10 MB (put them on the drive / HF instead): " + ", ".join(big)
