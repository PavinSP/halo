"""Fallback for RC-01 if Modal credits are late: the same Halo smoke test on Hugging Face Jobs.

Needs: `pip install -U "huggingface_hub>=1.8.0"`, `hf auth login` with a token that has job.write,
a Pro plan with compute billing on, and a positive credit balance (Halo's human-docs/huggingface-jobs.md).
Cost: one H200 at about $5/h; the job is capped at 30 minutes, so at most about $2.50.

Usage:
    python scripts/hf_job_smoke.py            # print what would run
    python scripts/hf_job_smoke.py --launch   # submit the job
Then watch it with: hf jobs logs <job id>
"""

import argparse

IMAGE = "public.ecr.aws/whitecircle/halo:hopper-1.3.0"
COMMAND = [
    "halo", "launch", "sft", "examples/sft/qwen3/qwen3-4b-ultrachat-lora.yaml",
    "--max_steps=5", "--save_strategy=no", "--eval_strategy=no", "--report_to=none",
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--launch", action="store_true", help="submit the job (costs credits)")
    p.add_argument("--flavor", default="h200", help="h200 (Hopper) or rtx-pro-6000 (Blackwell)")
    a = p.parse_args()
    image = IMAGE if a.flavor.startswith("h200") else IMAGE.replace("hopper", "blackwell")
    print(f"image:   {image}\nflavor:  {a.flavor}\ncommand: {' '.join(COMMAND)}\ntimeout: 30m")
    if not a.launch:
        print("not launched (add --launch)")
        return

    from huggingface_hub import get_token, run_job

    token = get_token()
    if not token:
        raise SystemExit("Run `hf auth login` first.")
    job = run_job(
        image=image,
        command=COMMAND,
        flavor=a.flavor,
        timeout="30m",
        name="tastealign-rc01-smoke",
        env={"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"},
        secrets={"HF_TOKEN": token},
    )
    print(f"submitted {job.id}: {job.url}")


if __name__ == "__main__":
    main()
