"""Start a vLLM OpenAI-compatible server for one model, wait until it answers, run tastealign.eval.run against it, stop it.

A first test of the eval path inside Halo's vLLM image (run card kind `module_vllm`). It is NOT the final one-command
eval for the judges (scripts/eval.sh, owned by evaluation owner); it shows that a model can be served and scored in that image.

    python -m tastealign.eval.serve_and_run --model Qwen/Qwen3-4B-Instruct-2507 --dev-items 12 \\
        --out /mnt/halo/results/eval-smoke.json

--dev-items N builds N items from the eval templates (templates_to_items, --item-seed) into a temporary file, so no
item file has to be committed; --items uses a ready file instead. Every other setting goes to tastealign.eval.run.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def server_command(model: str, port: int, max_model_len: int, seed: int, gpu_memory: float) -> list[str]:
    return [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", model, "--port", str(port),
            "--max-model-len", str(max_model_len), "--seed", str(seed), "--gpu-memory-utilization", str(gpu_memory)]


def wait_until_ready(proc: subprocess.Popen, base_url: str, timeout: float, poll: float = 2.0) -> None:
    """Return once GET <base_url>/models answers 200. Raise if the server process ends first or `timeout` passes."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"the model server exited with code {proc.returncode} before it was ready")
        try:
            with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=5) as r:
                if r.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(poll)
    raise TimeoutError(f"the model server did not answer at {base_url} within {timeout:.0f} s")


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main(argv: list[str] | None = None, server_cmd: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Serve a model with vLLM and score it with tastealign.eval.run.")
    ap.add_argument("--model", required=True)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--items", type=Path)
    src.add_argument("--dev-items", type=int, help="build this many items from the eval templates")
    ap.add_argument("--item-seed", type=int, default=0)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--max-model-len", type=int, default=4096)
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.85)
    ap.add_argument("--wait", type=float, default=900, help="seconds to wait for the server")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=700)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        items = a.items
        if items is None:
            from tastealign.eval import templates_to_items
            items = Path(tmp) / "dev_items.jsonl"
            if templates_to_items.main(["--limit", str(a.dev_items), "--seed", str(a.item_seed), "--out", str(items)]) != 0:
                print("could not build dev items from the templates", file=sys.stderr)
                return 2
        base_url = f"http://127.0.0.1:{a.port}/v1"
        cmd = server_cmd or server_command(a.model, a.port, a.max_model_len, a.seed, a.gpu_memory_utilization)
        print("starting:", " ".join(cmd), file=sys.stderr, flush=True)
        t0 = time.time()
        proc = subprocess.Popen(cmd)
        try:
            wait_until_ready(proc, base_url, a.wait)
            print(f"server ready after {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
            from tastealign.eval import run
            return run.main(["--items", str(items), "--base-url", base_url, "--model", a.model, "--seed", str(a.seed),
                             "--temperature", str(a.temperature), "--max-tokens", str(a.max_tokens), "--out", str(a.out)])
        finally:
            stop(proc)


if __name__ == "__main__":
    raise SystemExit(main())
