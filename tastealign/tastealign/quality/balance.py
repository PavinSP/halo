"""Coverage and balance summaries for the generated master dataset."""

from collections import Counter, defaultdict
from collections.abc import Mapping

from tastealign import vocab


FAMILIES = (
    "S1_ownership",
    "S2_temporal",
    "S3_update",
    "S4_hidden",
    "S5_conflict",
    "S6_implicit_control",
)
DEFAULT_FAMILY_TARGETS = {
    # Full generation targets include both train and validation rows.
    "S1_ownership": 550,
    "S2_temporal": 550,
    "S3_update": 550,
    "S4_hidden": 550,
    "S5_conflict": 440,
    "S6_implicit_control": 660,
}


def _value(obj, key, default=None):
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _items(value):
    return list(value or [])


def _owner_bucket(for_whom):
    owner = str(for_whom or "").casefold()
    if owner == "self":
        return "self only"
    if owner.startswith("self+") or "+self" in owner:
        return "group (self + other)"
    if owner:
        return "other person only"
    return "unspecified"


def summarize_balance(records, family_targets=None):
    """Count the main coverage dimensions without changing or resampling data."""
    records = list(records)
    family_counts = Counter({family: 0 for family in FAMILIES})
    cuisine_diet = defaultdict(Counter)
    allergen_counts = Counter({allergen: 0 for allergen in vocab.EU14})
    records_with_hard_allergen = 0
    turns_counts = Counter()
    owner_counts = Counter()
    error_type_counts = Counter()

    for record in records:
        family = _value(record, "family", "unspecified")
        family_counts[family] += 1

        gold = _value(record, "gold_state", {}) or {}
        hard = _items(_value(gold, "hard", []))
        soft = _items(_value(gold, "soft", []))

        diet = next((item for item in hard if item in vocab.DIETS), "unspecified")
        cuisines = [item for item in soft if item in vocab.CUISINES] or ["unspecified"]
        for cuisine in cuisines:
            cuisine_diet[cuisine][diet] += 1

        row_allergens = [allergen for allergen in vocab.EU14 if f"no {allergen}" in hard]
        if row_allergens:
            records_with_hard_allergen += 1
        allergen_counts.update(row_allergens)

        messages = _items(_value(record, "messages", []))
        user_turns = sum(
            1 for message in messages
            if _value(message, "role", "") == "user"
        )
        turns_counts[user_turns] += 1

        owner_counts[_owner_bucket(_value(gold, "for_whom", ""))] += 1

        for rejected in _items(_value(record, "rejected", [])):
            error_type = _value(rejected, "error_type", "unspecified")
            error_type_counts[error_type] += 1

    targets = DEFAULT_FAMILY_TARGETS if family_targets is None else family_targets
    family_target_comparison = {}
    for family, target in targets.items():
        actual = family_counts[family]
        difference = actual - target
        family_target_comparison[family] = {
            "actual": actual,
            "target": target,
            "difference": difference,
            "within_5_percent": (
                abs(difference) / target <= 0.05 if target else actual == 0
            ),
        }

    allergen_coverage = {
        allergen: {
            "records": allergen_counts[allergen],
            "share_of_records_with_hard_allergen": (
                allergen_counts[allergen] / records_with_hard_allergen
                if records_with_hard_allergen else 0.0
            ),
            "meets_2_percent_target": (
                allergen_counts[allergen] / records_with_hard_allergen >= 0.02
                if records_with_hard_allergen else False
            ),
        }
        for allergen in vocab.EU14
    }

    total_records = len(records)
    multi_person_records = owner_counts["group (self + other)"]
    cuisine_diet_shares = [
        count / total_records for counts in cuisine_diet.values() for count in counts.values()
    ] if total_records else []

    return {
        "record_count": len(records),
        "family_counts": dict(family_counts),
        "family_target_comparison": family_target_comparison,
        "cuisine_by_diet": {
            cuisine: dict(counts)
            for cuisine, counts in sorted(cuisine_diet.items())
        },
        "allergen_counts": dict(allergen_counts),
        "records_with_hard_allergen": records_with_hard_allergen,
        "allergen_coverage": allergen_coverage,
        "user_turn_counts": dict(sorted(turns_counts.items())),
        "owner_counts": dict(owner_counts),
        "multi_person_share": multi_person_records / total_records if total_records else 0.0,
        "meets_25_percent_multi_person_target": (
            multi_person_records / total_records >= 0.25 if total_records else False
        ),
        "largest_cuisine_diet_cell_share": max(cuisine_diet_shares, default=0.0),
        "meets_12_percent_cuisine_diet_cell_target": (
            max(cuisine_diet_shares, default=0.0) <= 0.12 if total_records else False
        ),
        "rejected_error_type_counts": dict(error_type_counts),
    }
