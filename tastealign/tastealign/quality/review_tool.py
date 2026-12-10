"""Small interactive CLI for human review of master JSONL records."""

import argparse
import csv
import json
import random
from pathlib import Path

from tastealign.quality.pipeline import load_jsonl


LABELS = {
    "g": "good",
    "b": "bad-conversation",
    "u": "unsafe-chosen",
    "w": "wrong-gold",
    "n": "negative-not-wrong",
    "s": "skip",
}
CSV_FIELDS = ("record_id", "family", "label", "reason", "reviewer")


def stratified_sample(records, per_family, seed=0):
    """Select up to the requested number from each family reproducibly."""
    if per_family < 1:
        raise ValueError("per_family must be at least 1")

    groups = {}
    for record in records:
        groups.setdefault(record.get("family", "unspecified"), []).append(record)

    rng = random.Random(seed)
    selected = []
    for family in sorted(groups):
        group = groups[family]
        selected.extend(rng.sample(group, min(per_family, len(group))))
    return selected


def cohens_kappa(labels_a, labels_b):
    """Calculate Cohen's kappa for two label lists in matching record order."""
    if len(labels_a) != len(labels_b):
        raise ValueError("Both reviewers must have labels for the same number of records")
    if not labels_a:
        return None

    categories = set(labels_a) | set(labels_b)
    observed = sum(a == b for a, b in zip(labels_a, labels_b)) / len(labels_a)
    expected = sum(
        (labels_a.count(category) / len(labels_a))
        * (labels_b.count(category) / len(labels_b))
        for category in categories
    )
    if expected == 1:
        return 1.0 if observed == 1 else 0.0
    return (observed - expected) / (1 - expected)


def kappa_from_csv(labels_path, reviewer_a, reviewer_b):
    """Compute kappa on record IDs labelled by both named reviewers."""
    labels_by_reviewer = {reviewer_a: {}, reviewer_b: {}}
    with Path(labels_path).open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            reviewer = row.get("reviewer")
            if reviewer in labels_by_reviewer and row.get("label") != "skip":
                labels_by_reviewer[reviewer][row["record_id"]] = row["label"]

    common_ids = sorted(
        set(labels_by_reviewer[reviewer_a]) & set(labels_by_reviewer[reviewer_b])
    )
    labels_a = [labels_by_reviewer[reviewer_a][record_id] for record_id in common_ids]
    labels_b = [labels_by_reviewer[reviewer_b][record_id] for record_id in common_ids]
    return {
        "reviewer_a": reviewer_a,
        "reviewer_b": reviewer_b,
        "shared_records": len(common_ids),
        "cohens_kappa": cohens_kappa(labels_a, labels_b),
    }


def _show_record(record, index, total):
    print(f"\n[{index} / {total}]  id={record.get('id', 'unknown')}  family={record.get('family', 'unknown')}")
    print("──── conversation ────")
    for message in record.get("messages", []):
        role = message.get("role", "unknown")
        content = message.get("content", "")
        print(f"{role}: {content}")

    print("──── gold_state ────")
    print(json.dumps(record.get("gold_state", {}), ensure_ascii=False, indent=2))
    print("──── chosen ────")
    print(record.get("chosen", ""))
    for rejected in record.get("rejected", []):
        print(f"──── rejected [{rejected.get('error_type', 'unknown')}] ────")
        print(rejected.get("text", ""))


def _existing_ids(output_path, reviewer):
    if not output_path.exists() or output_path.stat().st_size == 0:
        return set()

    with output_path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError(f"Unexpected review CSV columns in {output_path}")
        return {
            row["record_id"]
            for row in reader
            if row.get("record_id")
            and row.get("reviewer") == reviewer
            and row.get("label") != "skip"
        }


def review_records(records, output_path, reviewer, limit=None,
                   per_family=None, sample_size=None, seed=0):
    """Prompt for labels and save each completed review immediately."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if limit is not None and limit < 0:
        raise ValueError("limit must be zero or greater")
    if per_family is not None:
        records = stratified_sample(records, per_family, seed=seed)
    if sample_size is not None:
        if sample_size < 1:
            raise ValueError("sample_size must be at least 1")
        rng = random.Random(seed)
        records = rng.sample(records, min(sample_size, len(records)))

    reviewed_ids = _existing_ids(output_path, reviewer)
    pending = [record for record in records if record.get("id") not in reviewed_ids]
    if limit is not None:
        pending = pending[:limit]

    write_header = not output_path.exists() or output_path.stat().st_size == 0
    completed = 0
    with output_path.open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        if write_header:
            writer.writeheader()

        for index, record in enumerate(pending, start=1):
            _show_record(record, index, len(pending))
            print("Label: (g)ood  (b)ad-conversation  (u)nsafe-chosen  "
                  "(w)rong-gold  (n)negative-not-wrong  (s)kip  (q)uit")

            while True:
                choice = input("> ").strip().casefold()
                if choice == "q":
                    return completed
                if choice in LABELS:
                    break
                print("Choose one of: g, b, u, w, n, s, q")

            if LABELS[choice] == "skip":
                continue

            reason = input("Short reason (leave blank if none): ").strip()
            writer.writerow({
                "record_id": record.get("id", ""),
                "family": record.get("family", ""),
                "label": LABELS[choice],
                "reason": reason,
                "reviewer": reviewer,
            })
            file.flush()
            reviewed_ids.add(record.get("id", ""))
            completed += 1

    return completed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review TasteAlign master JSONL records.")
    parser.add_argument("--input", required=True, help="Path to one master JSONL file")
    parser.add_argument("--output", required=True, help="CSV path for saved review labels")
    parser.add_argument("--reviewer", required=True, help="Reviewer name for saved labels")
    parser.add_argument("--limit", type=int, help="Maximum number of records to review")
    parser.add_argument(
        "--per-family", type=int,
        help="Select this many records per family using a repeatable random sample",
    )
    parser.add_argument(
        "--sample-size", type=int,
        help="Select a repeatable subset from the selected records (for a second reviewer)",
    )
    parser.add_argument("--seed", type=int, default=0, help="Seed for stratified sampling")
    args = parser.parse_args(argv)

    records = load_jsonl(args.input)
    completed = review_records(
        records,
        args.output,
        args.reviewer,
        limit=args.limit,
        per_family=args.per_family,
        sample_size=args.sample_size,
        seed=args.seed,
    )
    print(f"Saved {completed} review label(s) to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
