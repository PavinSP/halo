# Run cards

Only Pavin can start anything that costs credits. A run card is how you ask him to: you decide every parameter in a reviewed file, and he presses start. Schedule of all cards: `../plan/00_PROJECT_OVERVIEW.md` §0.2.

## 1. Write a card (owner)

1. Test it for free first: Ollama on a few items, `--dry-run` for data generation, converter row/token stats for training.
2. Put every parameter in a config in this repo (e.g. `configs/sft.yaml`). Pavin never edits parameters.
3. Copy `runs/TEMPLATE.yaml` to `runs/RC-xx.yaml` and fill it in. Fields:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | `RC-xx`; a retry is `RC-xxb`. Also the log name `/logs/RC-xx.log` |
| `title` | yes | one line |
| `owner` | yes | you: you say go/stop and you fix it if it fails |
| `release_tag` | | the release Pavin checks out before launching |
| `kind` | yes | `smoke`, `datagen`, `train`, `merge`, `module`, `module_vllm`, `reproduce` |
| `max_minutes` | yes | 1–480; hard stop, exit code 124 |
| `estimate` | yes | minutes and dollars; GPU cost = minutes / 60 × $3.95 (one H100) |
| `args` | | dict passed to the Modal function (see below) |
| `before_launch` | | commands Pavin runs by hand first (e.g. a private `hf upload`) |
| `go_if` / `stop_if` | | what the first 2 minutes of log must show / when to kill it |
| `returns` | | volume paths `scripts/fetch_card.sh` downloads; always include the log |
| `share_to` | | where the outputs go (shared drive), never git |

4. Check it, still free (needs only `pyyaml`):
   ```bash
   python training/modal_train.py --card runs/RC-xx.yaml   # validates and prints the exact command
   ```
5. PR the card (with the config if it changed), get it merged, ask for a release tag, then post in chat:
   `RUN CARD RC-xx · what · tag release-YYYYMMDD-HHMM · est. 40 min / $2.6 · launch Thu 13:00 · call link`

## 2. Kinds and their `args`

Config paths in cards are **relative to the repo root** (`configs/sft.yaml`). Volume paths start with `/mnt/halo/` inside the container; `returns` lists them from the volume root (`/checkpoints/...`, `/logs/...`).

| Kind | `args` | What runs |
|---|---|---|
| `smoke` | none (`{}`) | Halo's Qwen3-4B LoRA SFT example, 5 steps |
| `datagen` | `config`, `out`, `seed` | `python -m tastealign.datagen.generate` on CPU; output in `/mnt/halo/data/<out>` |
| `train` | `stage`, `config`, `run_name`, `extra` | `halo launch <stage> <config> --output_dir=/mnt/halo/checkpoints/<run_name> <extra>`; stage `sft`, `smpo`, `dpo` (or `preference/smpo`, `preference/dpo`) |
| `merge` | `adapter_dir`, `output_dir` | `halo run merge-peft-adapters`; both absolute volume paths |
| `module` | `name`, `args` | `python -m <name> <args>`; `name` must start with `tastealign.`, `args` is one string |
| `module_vllm` | `name`, `args` | as `module`, launched with `training/modal_vllm.py::run_card`, in Halo's vLLM image (`halo:vllm-0.32.0-1.3.0`): general check (lm-eval with vLLM), tool-use eval, fast generation |
| `reproduce` | `run_name` (optional, default `reproduce`) | links `/workspace/checkpoints` to a new, empty `checkpoints/reproduce-<run_name>` on the volume (refuses a used folder), then runs `bash training/reproduce.sh` |

Any other `args` key is refused before launch.

## 3. Launch (Pavin, on a call with the owner)

```bash
git fetch --tags && git checkout <release_tag>
# run any before_launch lines by hand
modal run --detach training/modal_train.py::run_card --card runs/RC-xx.yaml
```

The owner watches the first ~2 minutes of log and says **go** (`go_if` holds) or **stop** (`modal app stop tastealign`).

## 4. After the run

- Pavin: `bash scripts/fetch_card.sh runs/RC-xx.yaml` → `runs_out/RC-xx/`, then copies it to `share_to`.
- Owner: add a row to `experiments/EXPERIMENT_LOG.md` within 1 hour.
- Failed? Exit 124 means `max_minutes` was hit. Otherwise Pavin sends you the log; you fix it, merge, and post `RC-xxb` for the next window.
