"""Exact and near-duplicate removal for master records."""

import hashlib
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping


def _value(record, key, default=None):
    """Read a field from either a JSON dict or a Pydantic record."""
    if isinstance(record, Mapping):
        return record.get(key, default)
    return getattr(record, key, default)


def normalized_user_text(record):
    """Return normalized user text; assistant and system text are excluded."""
    messages = _value(record, "messages", []) or []
    user_messages = []

    for message in messages:
        role = message.get("role") if isinstance(message, Mapping) else getattr(message, "role", None)
        content = message.get("content", "") if isinstance(message, Mapping) else getattr(message, "content", "")
        if role == "user":
            user_messages.append(str(content))

    text = "\n".join(user_messages)
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"\s+", " ", text).strip()


def _record_id(record):
    return _value(record, "id", "")


def remove_exact_duplicates(records):
    """Keep the first record for each identical normalized user conversation."""
    first_id_by_hash = {}
    kept = []
    duplicates = []

    for record in records:
        text = normalized_user_text(record)
        # An empty conversation cannot establish that two records are duplicates.
        if not text:
            kept.append(record)
            continue

        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest in first_id_by_hash:
            duplicates.append({
                "duplicate_id": _record_id(record),
                "kept_id": first_id_by_hash[digest],
                "method": "exact",
            })
            continue

        first_id_by_hash[digest] = _record_id(record)
        kept.append(record)

    return kept, duplicates


def _shingles(text, size):
    words = re.findall(r"\w+", text, flags=re.UNICODE)
    if not words:
        return set()
    if len(words) < size:
        return {tuple(words)}
    return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}


def remove_near_duplicates(records, threshold=0.8, shingle_size=5):
    """Remove near-duplicate conversations using 5-gram Jaccard similarity.

    A standard-library inverted index narrows comparisons to records that share
    at least one shingle. The first record in input order is kept.
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be greater than 0 and at most 1")
    if shingle_size < 1:
        raise ValueError("shingle_size must be at least 1")

    kept = []
    kept_shingles = []
    records_by_shingle = defaultdict(set)
    duplicates = []

    for record in records:
        text = normalized_user_text(record)
        shingles = _shingles(text, shingle_size)
        if not shingles:
            kept.append(record)
            kept_shingles.append(shingles)
            continue

        candidate_indices = set()
        for shingle in shingles:
            candidate_indices.update(records_by_shingle[shingle])

        match = None
        for index in sorted(candidate_indices):
            previous = kept_shingles[index]
            union_size = len(shingles | previous)
            similarity = len(shingles & previous) / union_size if union_size else 1.0
            if similarity >= threshold:
                match = (index, similarity)
                break

        if match is not None:
            index, similarity = match
            duplicates.append({
                "duplicate_id": _record_id(record),
                "kept_id": _record_id(kept[index]),
                "method": "near",
                "jaccard_similarity": round(similarity, 4),
            })
            continue

        new_index = len(kept)
        kept.append(record)
        kept_shingles.append(shingles)
        for shingle in shingles:
            records_by_shingle[shingle].add(new_index)

    return kept, duplicates


def deduplicate_records(records, threshold=0.8, shingle_size=5):
    """Remove exact duplicates first, then near duplicates; preserve input order."""
    exact_kept, exact_duplicates = remove_exact_duplicates(records)
    final_kept, near_duplicates = remove_near_duplicates(
        exact_kept,
        threshold=threshold,
        shingle_size=shingle_size,
    )
    return final_kept, exact_duplicates + near_duplicates
