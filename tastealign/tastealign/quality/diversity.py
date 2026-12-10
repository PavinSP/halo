"""Lexical and answer-diversity measures plus quality-report plots."""

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path


def _value(obj, key, default=None):
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def user_tokens(record):
    """Return normalized word tokens from user turns only."""
    tokens = []
    for message in _value(record, "messages", []) or []:
        if _value(message, "role", "") == "user":
            text = str(_value(message, "content", "")).casefold()
            tokens.extend(re.findall(r"\w+", text, flags=re.UNICODE))
    return tokens


def distinct_n(records, n):
    """Compute unique n-grams divided by all n-grams across user turns."""
    if n < 1:
        raise ValueError("n must be at least 1")

    counts = Counter()
    total = 0
    for record in records:
        tokens = user_tokens(record)
        ngrams = [tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]
        counts.update(ngrams)
        total += len(ngrams)

    return len(counts) / total if total else 0.0


def dish_frequencies(records):
    """Count the dish named on each chosen answer's Dish: line."""
    display_names = {}
    counts = Counter()

    for record in records:
        chosen = str(_value(record, "chosen", ""))
        dish = next(
            (line.split(":", 1)[1].strip() for line in chosen.splitlines()
             if line.strip().casefold().startswith("dish:")),
            "",
        )
        if dish:
            key = dish.casefold()
            display_names.setdefault(key, dish)
            counts[key] += 1

    total = sum(counts.values())
    return [
        {
            "dish": display_names[key],
            "count": count,
            "share": count / total if total else 0.0,
        }
        for key, count in counts.most_common()
    ]


def summarize_diversity(records, baseline_records=None):
    """Return lexical diversity and dish repetition stats, optionally vs baseline."""
    records = list(records)
    dishes = dish_frequencies(records)
    summary = {
        "distinct_2": distinct_n(records, 2),
        "distinct_3": distinct_n(records, 3),
        "top_20_dishes": dishes[:20],
        "most_common_dish_share": dishes[0]["share"] if dishes else 0.0,
        "meets_3_percent_dish_target": dishes[0]["share"] <= 0.03 if dishes else True,
    }
    if baseline_records is not None:
        baseline_records = list(baseline_records)
        summary["baseline"] = {
            "distinct_2": distinct_n(baseline_records, 2),
            "distinct_3": distinct_n(baseline_records, 3),
        }
    return summary


def write_quality_plots(balance_summary, diversity_summary, output_dir):
    """Save the basic coverage and diversity plots as small PNG files."""
    try:
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise RuntimeError(
            "Quality plots need matplotlib installed in the active environment."
        ) from error

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    created = []

    def save_bar(title, labels, values, filename, ylabel="Records"):
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.bar(labels, values)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.tick_params(axis="x", labelrotation=35)
        fig.tight_layout()
        path = output_path / filename
        fig.savefig(path, dpi=140)
        plt.close(fig)
        created.append(path)

    family = balance_summary.get("family_counts", {})
    save_bar("Records by family", list(family), list(family.values()), "family_counts.png")

    cuisine_diet = balance_summary.get("cuisine_by_diet", {})
    if cuisine_diet:
        cuisines = list(cuisine_diet)
        diets = sorted({diet for counts in cuisine_diet.values() for diet in counts})
        matrix = [
            [cuisine_diet[cuisine].get(diet, 0) for diet in diets]
            for cuisine in cuisines
        ]
        fig, ax = plt.subplots(figsize=(max(7, len(diets) * 1.1), max(4, len(cuisines) * 0.35)))
        image = ax.imshow(matrix, aspect="auto", cmap="Blues")
        ax.set_xticks(range(len(diets)), labels=diets, rotation=35, ha="right")
        ax.set_yticks(range(len(cuisines)), labels=cuisines)
        ax.set_title("Cuisine by diet coverage")
        fig.colorbar(image, ax=ax, label="Records")
        fig.tight_layout()
        path = output_path / "cuisine_diet_heatmap.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        created.append(path)

    allergens = balance_summary.get("allergen_coverage", {})
    save_bar(
        "Hard allergen coverage share",
        list(allergens),
        [item["share_of_records_with_hard_allergen"] for item in allergens.values()],
        "allergen_coverage.png",
        ylabel="Share of records with a hard allergen",
    )

    turns = balance_summary.get("user_turn_counts", {})
    save_bar("User-turn count", list(map(str, turns)), list(turns.values()), "user_turns.png")

    owners = balance_summary.get("owner_counts", {})
    if owners:
        fig, ax = plt.subplots(figsize=(6, 6))
        ax.pie(list(owners.values()), labels=list(owners), autopct="%1.0f%%")
        ax.set_title("Meal owner coverage")
        fig.tight_layout()
        path = output_path / "owner_coverage.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        created.append(path)

    errors = balance_summary.get("rejected_error_type_counts", {})
    save_bar("Rejected-answer error types", list(errors), list(errors.values()), "rejected_errors.png")

    dishes = diversity_summary.get("top_20_dishes", [])
    save_bar(
        "Most common dishes",
        [item["dish"] for item in dishes],
        [item["count"] for item in dishes],
        "top_dishes.png",
    )

    diversity_labels = ["distinct-2", "distinct-3"]
    diversity_values = [
        diversity_summary.get("distinct_2", 0.0),
        diversity_summary.get("distinct_3", 0.0),
    ]
    baseline = diversity_summary.get("baseline")
    if baseline:
        diversity_labels += ["baseline-2", "baseline-3"]
        diversity_values += [baseline.get("distinct_2", 0.0), baseline.get("distinct_3", 0.0)]
    save_bar(
        "User-text lexical diversity",
        diversity_labels,
        diversity_values,
        "lexical_diversity.png",
        ylabel="Distinct n-gram ratio",
    )

    return created
