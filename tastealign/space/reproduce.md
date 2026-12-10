## Reproduce

From the root of a clean checkout of the public fork (Halo's public image, 1 GPU):

```bash
bash tastealign/training/reproduce.sh      # LoRA SFT, merge -> checkpoints/TasteAlign-Qwen3-4B (seed 42)
```

Score a model (3 seeds, 600 frozen test items, about 16 minutes on an H100):

```bash
bash tastealign/scripts/eval.sh --model tastealign-halo/TasteAlign-Qwen3-4B --split test --seeds 0 1 2
bash tastealign/scripts/eval.sh --model Qwen/Qwen3-4B-Instruct-2507 --split test --seeds 0 1 2
```
