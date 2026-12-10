# Eval results

The raw output of `scripts/eval.sh` behind every reported number: settings, summary scores, and each item with the model's answers and scores for seeds 0, 1 and 2. The run IDs are in `experiments/EXPERIMENT_LOG.md`.

Scores are in %.

| Model | Split | Pass | Safe | Hard-rule violations | File |
|---|---|---:|---:|---:|---|
| Base, short prompt | test (600) | 12.7 | 72.0 | 24.1 | `RC-06/Qwen__Qwen3-4B-Instruct-2507__test__format.json` |
| Base, short prompt | gold (77) | 29.4 | 61.5 | 31.2 | `RC-06/Qwen__Qwen3-4B-Instruct-2507__gold__format.json` |
| Base, long rules prompt | test | 38.3 | 69.8 | 27.4 | `RC-06/Qwen__Qwen3-4B-Instruct-2507__test__strong.json` |
| Base, long rules prompt | gold | 38.5 | 55.8 | 39.4 | `RC-06/Qwen__Qwen3-4B-Instruct-2507__gold__strong.json` |
| **SFT (submitted)** | test | 53.8 | 76.5 | 21.4 | `RC-07/mnt__halo__checkpoints__sft-002-merged__test__format.json` |
| **SFT (submitted)** | gold | 42.4 | 64.9 | 26.8 | `RC-07/mnt__halo__checkpoints__sft-002-merged__gold__format.json` |
| **SFT (submitted)** | val (300) | 53.6 | 77.8 | 19.7 | `RC-07/mnt__halo__checkpoints__sft-002-merged__val__format.json` |
| SFT + SMPO (ablation) | test | 50.3 | 75.6 | 20.9 | `RC-12/mnt__halo__checkpoints__smpo-rc12-merged__test__format.json` |
| SFT + SMPO (ablation) | gold | 46.3 | 73.2 | 18.6 | `RC-12/mnt__halo__checkpoints__smpo-rc12-merged__gold__format.json` |
| SFT + SMPO (ablation) | val | 49.9 | 77.8 | 18.6 | `RC-12/mnt__halo__checkpoints__smpo-rc12-merged__val__format.json` |

The model paths in the file names are where the merged checkpoints were during the runs. The submitted one is published as `tastealign-halo/TasteAlign-Qwen3-4B`.
