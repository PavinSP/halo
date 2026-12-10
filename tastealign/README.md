# TasteAlign

A 4B cooking assistant that keeps track of who wants what: whose preference it is, what has expired, what has changed, which ingredient hides a violation, and when a request conflicts with a hard rule.

Qwen3-4B-Instruct-2507, post-trained with White Circle's [Halo](https://github.com/whitecircle/halo) (LoRA SFT) for the Halo Competition, track `ft-hf`.

On 600 frozen test items the model passes 53.8%, against 12.7% for the base model with the same short prompt and 38.3% with a long rules prompt. **It is not safe for allergy decisions:** about one answer in five breaks a hard rule.

The full writeup is in [writeup/writeup.md](writeup/writeup.md).

## Reproduce

From the root of a checkout of the public fork, in Halo's 1.3.0 image with 1 GPU:

```bash
bash tastealign/training/reproduce.sh                                   # SFT, then merge
bash tastealign/scripts/eval.sh --model tastealign-halo/TasteAlign-Qwen3-4B --split test --seeds 0 1 2
```

## Layout

| Folder | Contents |
|---|---|
| `tastealign/` | ontology, data generation, validators, quality checks, training wrapper, evaluation |
| `configs/` | Halo configs |
| `training/` | `reproduce.sh` and the Modal launcher |
| `data/eval/` | frozen test and gold items |
| `results/` | raw outputs behind every reported number |
| `experiments/` | run log |
| `runs/` | run cards |
| `space/` | demo app |
| `tests/` | `pytest -q` |
