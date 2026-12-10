"""Sanity checks on the dish table (tastealign/knowledge/data/dishes.csv)."""
import csv
from pathlib import Path

from tastealign.knowledge.ontology import load_default
from tastealign.vocab import CUISINES

CSV = Path(__file__).resolve().parents[2] / "tastealign" / "knowledge" / "data" / "dishes.csv"


def rows():
    with open(CSV, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_every_dish_ingredient_is_in_the_ontology():
    names = load_default().by_name
    for r in rows():
        for n in r["ingredients"].split(";"):
            assert n.strip() in names, f"{r['dish']}: '{n}' is not in ingredients.csv"


def test_cuisines_are_from_the_vocab():
    assert all(r["cuisine"] in CUISINES for r in rows())


def test_dish_names_unique_and_not_ingredient_names():
    onto = load_default()
    seen = set()
    for r in rows():
        for n in [r["dish"]] + [a for a in r["aliases"].split(";") if a]:
            key = n.strip().lower()
            assert key not in seen and key not in onto.by_alias, key
            seen.add(key)
