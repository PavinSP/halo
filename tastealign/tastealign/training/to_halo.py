"""Convert TasteAlign master records into Halo SFT and preference JSONL."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

from tastealign.schema import MasterRecord


def _turn(message: dict) -> dict[str, str]:
    """{"content", "role"} in this order: Halo concatenates our SFT rows with UltraChat, whose message struct is
    (content, role), and arrow treats another field order as another type (RC-07 failed to load because of it)."""
    return {"content": message["content"], "role": message["role"]}


def to_sft(record: MasterRecord) -> dict[str, Any]:
    """Convert one master record into a Halo SFT row."""
    return {
        "messages": [
            _turn(m) for m in (*record.messages, {"role": "assistant", "content": record.chosen})
        ],
        "id": record.id,
        "family": record.family,
    }


def to_pref(record: MasterRecord) -> Iterator[dict[str, Any]]:
    """Yield one Halo preference row for each rejected answer."""
    for rejected in record.rejected:
        yield {
            "prompt": record.messages,
            "chosen": [{"role": "assistant", "content": record.chosen}],
            "rejected": [{"role": "assistant", "content": rejected.text}],
            "id": f"{record.id}::{rejected.error_type}",
            "error_type": rejected.error_type,
        }


def convert(master_path: Path, output_dir: Path) -> dict[str, Any]:
    """Read master JSONL and write Halo SFT, preference, and stats files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    family_counts: Counter[str] = Counter()
    error_counts: Counter[str] = Counter()
    sft_rows = 0
    pref_rows = 0

    with (
        master_path.open(encoding="utf-8") as source,
        (output_dir / "sft_train.jsonl").open("w", encoding="utf-8") as sft_file,
        (output_dir / "pref_train.jsonl").open("w", encoding="utf-8") as pref_file,
    ):
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue

            try:
                record = MasterRecord.model_validate_json(line)
            except Exception as exc:
                raise ValueError(
                    f"Invalid master record on line {line_number}: {exc}"
                ) from exc

            sft_file.write(json.dumps(to_sft(record), ensure_ascii=False) + "\n")
            sft_rows += 1
            family_counts[record.family] += 1

            for row in to_pref(record):
                pref_file.write(json.dumps(row, ensure_ascii=False) + "\n")
                pref_rows += 1
                error_counts[row["error_type"]] += 1

    stats = {
        "sft_rows": sft_rows,
        "pref_rows": pref_rows,
        "sft_rows_by_family": dict(sorted(family_counts.items())),
        "pref_rows_by_error_type": dict(sorted(error_counts.items())),
    }
    (output_dir / "stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert TasteAlign master JSONL into Halo datasets."
    )
    parser.add_argument("--master", required=True, help="Input master JSONL path")
    parser.add_argument("--out", required=True, help="Output directory")
    args = parser.parse_args()

    stats = convert(Path(args.master), Path(args.out))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
