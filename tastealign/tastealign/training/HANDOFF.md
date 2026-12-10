# Halo converter handoff

## What it does

`to_halo.py` reads TasteAlign master records from a JSONL file and validates
each row against `tastealign.schema.MasterRecord`. It writes Halo-ready SFT
and preference JSONL files plus conversion counts. Conversion runs locally;
it does not use a GPU, competition credits, or API keys.

## Run it

From the `tastealign-uni` repository root, with the project virtual environment
active:

```bash
python -m tastealign.training.to_halo \
  --master "/path/to/master_train.jsonl" \
  --out "/path/to/RC-04"
```

Use a real path for `--master` and an output path outside the Git repository
(or in an ignored handoff directory). Keep generated datasets out of Git.

## Outputs

- `sft_train.jsonl`: one row per master record. The original conversation is
  followed by the chosen answer as the final assistant message.
- `pref_train.jsonl`: one row per rejected answer, paired with the record's
  chosen answer and labeled with its `error_type`.
- `stats.json`: SFT and preference row totals, SFT counts by family, and
  preference counts by error type.

Example `stats.json` for one record with two rejected answers:

```json
{
  "sft_rows": 1,
  "pref_rows": 2,
  "sft_rows_by_family": {"S1_ownership": 1},
  "pref_rows_by_error_type": {"F1_owner": 1, "F2_temp_ignored": 1}
}
```

Invalid records raise an error that identifies the input line number. The
converter test file covers output structure and counts. The developer reported
the full repository test suite passing: 305 passed.

## Run cost

Local CPU only; no GPU time or paid credits required.
