# Submission

## Track

- Track: ft-hf
- Model: Qwen/Qwen3-4B-Instruct-2507
- Category (optimization tracks): not applicable
- Reference row (optimization tracks): not applicable
- Best-use tracks: modal, nebius
- Team lead: @PavinSP
- Branch of the public fork that holds the final code: work

## What changed and why

We post-trained Qwen3-4B-Instruct-2507 with Halo (LoRA SFT, then merged) so a small cooking assistant keeps track of whose food preference applies, which preferences are temporary or updated, and which ingredients hide a violation. The training data, FoodPrefAlign, is 2,977 synthetic conversations, plus 400 UltraChat rows; rules code decides which constraints apply and a teacher model writes the chat and the answers. FoodPrefBench, a seeded item generator with a deterministic scorer, plus a gold set, measures the result. All code is under `tastealign/`; the recipe is `tastealign/configs/sft.yaml`. An SMPO stage was tried and left out because it scored lower on validation.

## Result

FoodPrefBench pass rate on 600 frozen test items: **12.7% → 53.8%** (1×H100, 3 eval seeds, training seed 42, temperature 0.7, top_p 0.8, top_k 20, max 400 new tokens, same short prompt for both).

| Measured point | Without | With |
|---|---:|---:|
| Test, pass rate | 12.7 | 53.8 |
| Test, base with a long rules prompt vs ours with the short prompt | 38.3 | 53.8 |
| Gold set (77 items), pass rate | 29.4 | 42.4 |
| Test, safe rate (higher is better) | 72.0 | 76.5 |
| Test, hard-rule violation rate (lower is better) | 24.1 | 21.4 |
| Test, safe rate on hidden-ingredient items (worse) | 54.3 | 49.3 |
| Test, safe rate on updated-preference items (worse) | 90.7 | 85.7 |
| Test, applies a rule that should not apply (worse) | 3.2 | 15.3 |
| Test, states a hard rule nobody gave (worse) | 9.0 | 20.1 |

## How to reproduce

```bash
bash tastealign/scripts/eval.sh --model tastealign-halo/TasteAlign-Qwen3-4B --split test --seeds 0 1 2
```

1 GPU, measured on an H100, about 16 minutes. To retrain: `bash tastealign/training/reproduce.sh`.

## What it builds on

- [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- [UltraChat 200k](https://huggingface.co/datasets/HuggingFaceH4/ultrachat_200k) (400 rows)

## Limits

Not safe for allergy decisions: about one test answer in five still breaks a hard rule. Weaker than the base model on hidden ingredients and updated preferences, and more often applies rules that should not apply or states rules nobody gave. The gain over a long rules prompt on the 77-item gold set is small and may be noise. It sometimes mentions a city or season that nobody gave. Training data is synthetic and English only.

## Acknowledgment

- Rules read and accepted by: @PavinSP, 2026-12-10
