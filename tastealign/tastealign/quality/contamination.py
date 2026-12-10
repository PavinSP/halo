"""Cross-split exact, near-duplicate, and 13-gram overlap checks."""

from collections import defaultdict
from collections.abc import Mapping

from tastealign.quality.dedup import _shingles, normalized_user_text


def _value(record, key, default=None):
    if isinstance(record, Mapping):
        return record.get(key, default)
    return getattr(record, key, default)


def _record_id(record):
    return _value(record, "id", "")


def compare_sets(train_records, reference_records, reference_name, near_threshold=0.8):
    """Compare training records against one held-out reference set.

    The 13-gram score is the largest fraction of a training record's 13-grams
    found in any one reference record. Exact overlaps are reported separately
    and are not double-counted as near overlaps.
    """
    if not 0 < near_threshold <= 1:
        raise ValueError("near_threshold must be greater than 0 and at most 1")

    train_records = list(train_records)
    reference_records = list(reference_records)

    reference_by_text = defaultdict(list)
    reference_shingles = []
    reference_index = defaultdict(set)
    reference_ids = []

    for index, record in enumerate(reference_records):
        text = normalized_user_text(record)
        reference_by_text[text].append(_record_id(record))
        shingles = _shingles(text, 5)
        reference_shingles.append(shingles)
        reference_ids.append(_record_id(record))
        for shingle in shingles:
            reference_index[shingle].add(index)

    reference_13grams = [_shingles(normalized_user_text(r), 13) for r in reference_records]
    reference_13gram_index = defaultdict(set)
    for index, grams in enumerate(reference_13grams):
        for gram in grams:
            reference_13gram_index[gram].add(index)
    exact_pairs = []
    near_pairs = []
    max_13gram_overlap = 0.0
    max_overlap_pair = None

    for train_record in train_records:
        train_text = normalized_user_text(train_record)
        train_id = _record_id(train_record)
        exact_matches = reference_by_text.get(train_text, []) if train_text else []
        exact_pairs.extend(
            {"train_id": train_id, "reference_id": ref_id}
            for ref_id in exact_matches
        )

        train_shingles = _shingles(train_text, 5)
        candidate_indices = set()
        for shingle in train_shingles:
            candidate_indices.update(reference_index[shingle])

        if not exact_matches:
            for index in sorted(candidate_indices):
                reference_grams = reference_shingles[index]
                union = train_shingles | reference_grams
                similarity = len(train_shingles & reference_grams) / len(union) if union else 0.0
                if similarity >= near_threshold:
                    near_pairs.append({
                        "train_id": train_id,
                        "reference_id": reference_ids[index],
                        "jaccard_similarity": round(similarity, 4),
                    })

        train_13grams = _shingles(train_text, 13)
        if train_13grams:
            # Use only reference rows sharing a 13-gram as candidates.
            candidates_13 = set()
            for gram in train_13grams:
                candidates_13.update(reference_13gram_index[gram])

            for index in candidates_13:
                overlap = len(train_13grams & reference_13grams[index]) / len(train_13grams)
                if overlap > max_13gram_overlap:
                    max_13gram_overlap = overlap
                    max_overlap_pair = {
                        "train_id": train_id,
                        "reference_id": reference_ids[index],
                    }

    return {
        "reference": reference_name,
        "train_records": len(train_records),
        "reference_records": len(reference_records),
        "exact_overlap_count": len(exact_pairs),
        "exact_pairs": exact_pairs,
        "near_overlap_count": len(near_pairs),
        "near_threshold": near_threshold,
        "near_pairs": near_pairs,
        "max_13gram_overlap": round(max_13gram_overlap, 4),
        "max_13gram_pair": max_overlap_pair,
    }


def make_report(results):
    """Format comparison results as a concise Markdown contamination report."""
    lines = [
        "# Contamination report",
        "",
        "Near duplicates use 5-word-shingle Jaccard similarity. The 13-gram score is the",
        "largest fraction of a training record's 13-grams found in one reference record.",
        "",
        "| Comparison | Exact overlaps | Near overlaps | Near threshold | Max 13-gram overlap |",
        "|---|---:|---:|---:|---:|",
    ]
    for result in results:
        lines.append(
            f"| train vs {result['reference']} | {result['exact_overlap_count']} "
            f"| {result['near_overlap_count']} | {result['near_threshold']:.2f} "
            f"| {result['max_13gram_overlap']:.4f} |"
        )

    lines.extend(["", "## Flagged record pairs", ""])
    any_pairs = False
    for result in results:
        for pair in result["exact_pairs"]:
            any_pairs = True
            lines.append(
                f"- Exact: train `{pair['train_id']}` overlaps "
                f"`{pair['reference_id']}` in {result['reference']}."
            )
        for pair in result["near_pairs"]:
            any_pairs = True
            lines.append(
                f"- Near: train `{pair['train_id']}` overlaps "
                f"`{pair['reference_id']}` in {result['reference']} "
                f"(Jaccard {pair['jaccard_similarity']:.4f})."
            )
        max_pair = result.get("max_13gram_pair")
        if max_pair:
            lines.append(
                f"- Highest 13-gram overlap in {result['reference']}: train "
                f"`{max_pair['train_id']}` with `{max_pair['reference_id']}`."
            )
    if not any_pairs:
        lines.append("No exact or near-duplicate pairs were found.")
    return "\n".join(lines) + "\n"


def write_report(results, output_path):
    """Write the Markdown report after comparisons have been reviewed."""
    from pathlib import Path

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(make_report(results), encoding="utf-8")
    return output_path
