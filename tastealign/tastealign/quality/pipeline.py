"""Load, gate, clean, and export generated master records."""

import argparse
import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from tastealign.schema import MasterRecord
from tastealign.quality.dedup import deduplicate_records
from tastealign.quality.lengths import QWEN_MODEL_NAME, load_qwen_tokenizer, split_by_max_length
from tastealign.quality.balance import summarize_balance
from tastealign.quality.diversity import summarize_diversity, write_quality_plots


def load_jsonl(path):
    """Read JSON objects from a JSONL file, with useful line-number errors."""
    records = []

    with Path(path).open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON in {path}, line {line_number}"
                ) from error

            if not isinstance(record, dict):
                raise ValueError(
                    f"Expected a record object in {path}, line {line_number}"
                )

            records.append(record)

    return records


def load_jsonl_directory(input_dir):
    """Load records from all master_*.jsonl files in a directory."""
    input_path = Path(input_dir)
    files = sorted(input_path.glob("master_*.jsonl"))

    if not files:
        raise FileNotFoundError(
            f"No master_*.jsonl files found in {input_path}"
        )

    records = []
    for file_path in files:
        records.extend(load_jsonl(file_path))

    return records


def schema_gate(records):
    """Keep schema-valid records and count records that fail schema checks."""
    valid_records = []
    dropped = Counter()

    for record in records:
        try:
            valid_records.append(MasterRecord.model_validate(record))
        except ValidationError:
            dropped["schema"] += 1

    return valid_records, dropped


def validator_gate(records, validator):
    """Apply the shared validator contract and retain intended negatives only."""
    if not callable(validator):
        raise TypeError("validator must be a callable that checks one MasterRecord")

    kept = []
    dropped = Counter()
    for record in records:
        checks = validator(record)
        if not isinstance(checks, dict):
            raise TypeError("validate_record must return a dictionary of named checks")
        if "chosen_hard_ok" not in checks or "rejected_fail_as_intended" not in checks:
            raise ValueError(
                "validator results must include chosen_hard_ok and rejected_fail_as_intended"
            )
        if len(checks["rejected_fail_as_intended"]) != len(record.rejected):
            raise ValueError("validator must return one rejected check per rejected answer")

        # Old approach: this discarded checks already attached to the record.
        # record.checks = checks
        record.checks = {**(record.checks or {}), **checks}  # Keep old checks and add validator results.
        if not checks["chosen_hard_ok"]:
            dropped["chosen_unsafe"] += 1
            continue

        record.rejected = [
            rejected
            for rejected, valid in zip(
                record.rejected,
                checks["rejected_fail_as_intended"],
            )
            if valid
        ]
        if not record.rejected:
            # Keep this record for SFT; it simply won't make a preference pair.
            dropped["no_valid_negative"] += 1
        kept.append(record)

    return kept, dropped


def write_jsonl(records, path):
    """Write records as UTF-8 JSONL without changing their field values."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        for record in records:
            if isinstance(record, MasterRecord):
                record = record.model_dump(mode="json")
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    return output_path


def write_quality_report(summary, path):
    """Write pipeline, balance, and lexical diversity results in Markdown."""
    lines = [
        "# Data quality report",
        "",
        f"- Input records: {summary['input_records']}",
        f"- Output records: {summary['output_records']}",
        "",
        "## Drops and exclusions",
        "",
        "| Reason | Count |",
        "|---|---:|",
    ]
    for reason, count in sorted(summary["drop_counts"].items()):
        lines.append(f"| {reason} | {count} |")
    if not summary["drop_counts"]:
        lines.append("| None | 0 |")
    lines.extend([
        "",
        f"Exact duplicates removed: {summary['exact_duplicates']}",
        f"Near duplicates removed: {summary['near_duplicates']}",
        f"Overlength records removed: {summary['overlength_records']}",
        f"Kept for SFT without a valid negative: {summary['sft_only_records']}",
        "",
        "Review and contamination results are reported separately.",
        "",
    ])
    balance = summary.get("balance", {})
    if balance:
        lines.extend(["## Family coverage", "", "| Family | Count |", "|---|---:|"])
        for family, count in balance.get("family_counts", {}).items():
            lines.append(f"| {family} | {count} |")
        lines.extend(["", "## Allergen coverage", "", "| Allergen | Records | Share | Meets 2% target |", "|---|---:|---:|---|"])
        for allergen, info in balance.get("allergen_coverage", {}).items():
            lines.append(
                f"| {allergen} | {info['records']} "
                f"| {info['share_of_records_with_hard_allergen']:.1%} "
                f"| {'Yes' if info['meets_2_percent_target'] else 'No'} |"
            )
        lines.extend([
            "",
            f"Multi-person meal share: {balance.get('multi_person_share', 0.0):.1%} "
            f"({'meets' if balance.get('meets_25_percent_multi_person_target') else 'below'} 25% target).",
            "",
        ])

    diversity = summary.get("diversity", {})
    if diversity:
        lines.extend([
            "## Text and dish diversity",
            "",
            f"- Distinct-2: {diversity.get('distinct_2', 0.0):.4f}",
            f"- Distinct-3: {diversity.get('distinct_3', 0.0):.4f}",
            f"- Most common dish share: {diversity.get('most_common_dish_share', 0.0):.1%}",
            f"- Meets 3% most-common-dish target: {'Yes' if diversity.get('meets_3_percent_dish_target') else 'No'}",
            "",
            "### Top dishes",
            "",
            "| Dish | Count | Share |",
            "|---|---:|---:|",
        ])
        for dish in diversity.get("top_20_dishes", []):
            lines.append(f"| {dish['dish']} | {dish['count']} | {dish['share']:.1%} |")
        lines.append("")
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def run_pipeline(input_dir, output_dir, validator, max_length, tokenizer=None,
                 baseline_records=None, results_dir="results/quality"):
    """Run schema, validator, token-length, and deduplication gates."""
    records = load_jsonl_directory(input_dir)
    input_count = len(records)
    drop_counts = Counter()

    records, dropped = schema_gate(records)
    drop_counts.update(dropped)

    records, dropped = validator_gate(records, validator)
    dropped.pop("no_valid_negative", None)  # Kept for SFT; it is not a dropped row.
    drop_counts.update(dropped)

    if tokenizer is None:
        tokenizer = load_qwen_tokenizer()
    records, overlength = split_by_max_length(records, tokenizer, max_length)
    drop_counts["overlength"] += len(overlength)

    records, duplicate_rows = deduplicate_records(records)
    for duplicate in duplicate_rows:
        drop_counts[f"{duplicate['method']}_duplicate"] += 1

    output_dir = Path(output_dir)
    train_records = [record for record in records if record.split == "train"]
    val_records = [record for record in records if record.split == "val"]
    write_jsonl(train_records, output_dir / "master_train.jsonl")
    write_jsonl(val_records, output_dir / "master_val.jsonl")
    write_jsonl(overlength, output_dir / "overlength_records.jsonl")
    write_jsonl(duplicate_rows, output_dir / "duplicate_pairs.jsonl")

    balance_summary = summarize_balance(records)
    diversity_summary = summarize_diversity(records, baseline_records=baseline_records)
    write_jsonl([balance_summary], output_dir / "balance_summary.jsonl")
    write_jsonl([diversity_summary], output_dir / "diversity_summary.jsonl")
    write_quality_plots(balance_summary, diversity_summary, results_dir)

    summary = {
        "input_records": input_count,
        "output_records": len(records),
        "drop_counts": dict(drop_counts),
        "exact_duplicates": drop_counts["exact_duplicate"],
        "near_duplicates": drop_counts["near_duplicate"],
        "overlength_records": len(overlength),
        "sft_only_records": sum(not record.rejected for record in records),
        "balance": balance_summary,
        "diversity": diversity_summary,
    }
    write_quality_report(summary, output_dir / "quality_report.md")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Clean TasteAlign master JSONL records.")
    parser.add_argument("--in", dest="input_dir", required=True, help="Raw data directory")
    parser.add_argument("--out", dest="output_dir", required=True, help="Clean output directory")
    parser.add_argument("--max-length", type=int, required=True, help="Agreed SFT token limit")
    parser.add_argument("--model", default=QWEN_MODEL_NAME, help="Tokenizer model name")
    parser.add_argument("--results", default="results/quality", help="Directory for summary plots")
    args = parser.parse_args(argv)

    try:
        from tastealign.validators.report import validate_record
    except ImportError as error:
        raise SystemExit(
            "Validator module is not available yet. Add tastealign.validators.report.validate_record first."
        ) from error

    tokenizer = load_qwen_tokenizer(args.model)
    summary = run_pipeline(
        args.input_dir,
        args.output_dir,
        validate_record,
        args.max_length,
        tokenizer=tokenizer,
        results_dir=args.results,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
