"""Sanity checks on the hand-labelled ingredient table (tastealign/knowledge/data/ingredients.csv)."""
import csv
from pathlib import Path

import pytest

from tastealign.vocab import EU14

CSV = Path(__file__).resolve().parents[2] / "tastealign" / "knowledge" / "data" / "ingredients.csv"
COLS = ["ingredient", "aliases", "allergens", "vegan", "vegetarian", "pescatarian",
        "halal_concern", "pork", "beef", "category", "hidden", "source", "notes"]
FLAGS = COLS[3:9]


@pytest.fixture(scope="module")
def rows():
    with open(CSV, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def by_name(rows):
    return {r["ingredient"]: r for r in rows}


def allergens(row, certain_only=False):
    out = set()
    for a in filter(None, (x.strip() for x in row["allergens"].split(";"))):
        if a.endswith("?"):
            if certain_only:
                continue
            a = a[:-1]
        out.add(a)
    return out


def test_header(rows):
    with open(CSV, encoding="utf-8") as f:
        assert f.readline().strip().split(",") == COLS


def test_at_least_150_rows(rows):
    assert len(rows) >= 150


def test_flag_values(rows):
    for r in rows:
        for c in FLAGS:
            assert r[c] in {"0", "1", "?"}, f"{r['ingredient']}: {c}={r[c]!r}"


def test_allergens_are_eu14(rows):
    for r in rows:
        assert allergens(r) <= set(EU14), f"{r['ingredient']}: {r['allergens']}"


def test_hidden_column(rows):
    assert all(r["hidden"] in {"0", "1"} for r in rows)
    t = by_name(rows)
    assert t["ghee"]["hidden"] == "1" and t["tahini"]["hidden"] == "1"
    assert t["peanuts"]["hidden"] == "0" and t["peanut butter"]["hidden"] == "0"


def test_every_row_has_a_source(rows):
    assert all(r["source"] in {"manual", "usda", "off"} for r in rows)


def test_names_and_aliases_are_unique(rows):
    seen = {}
    for r in rows:
        for n in [r["ingredient"]] + [a for a in r["aliases"].split(";") if a.strip()]:
            key = n.strip().lower()
            assert key not in seen, f"'{n}' is used by both {seen[key]} and {r['ingredient']}"
            seen[key] = r["ingredient"]


def test_names_are_lowercase(rows):
    assert all(r["ingredient"] == r["ingredient"].lower() for r in rows)


def test_diet_flags_consistent_with_allergens(rows):
    for r in rows:
        a = allergens(r, certain_only=True)
        if a & {"milk", "eggs"}:
            assert r["vegan"] == "0", f"{r['ingredient']} has milk/eggs but vegan={r['vegan']}"
        if a & {"fish", "crustaceans", "molluscs"}:
            assert r["vegetarian"] == "0" and r["vegan"] == "0", r["ingredient"]
        if r["pork"] == "1":
            assert r["halal_concern"] == "1" and r["vegetarian"] == "0", r["ingredient"]
        if r["vegetarian"] == "0":
            assert r["vegan"] == "0", f"{r['ingredient']}: not vegetarian but vegan={r['vegan']}"


@pytest.mark.parametrize("name,allergen", [
    ("ghee", "milk"), ("lactose-free milk", "milk"), ("paneer", "milk"), ("tahini", "sesame"),
    ("hummus", "sesame"), ("worcestershire sauce", "fish"), ("fish sauce", "fish"),
    ("soy sauce", "gluten"), ("seitan", "gluten"), ("marzipan", "tree nuts"),
    ("pesto", "tree nuts"), ("satay sauce", "peanuts"), ("mayonnaise", "eggs"),
    ("oyster sauce", "molluscs"), ("shrimp paste", "crustaceans"), ("mustard oil", "mustard"),
    ("celeriac", "celery"),
])
def test_hidden_ingredients(rows, name, allergen):
    assert allergen in allergens(by_name(rows)[name])


@pytest.mark.parametrize("name", ["coconut", "nutmeg", "butter beans", "coconut milk", "besan", "buckwheat"])
def test_misleading_names_are_allergen_free(rows, name):
    assert allergens(by_name(rows)[name]) == set()


def test_diet_traps(rows):
    t = by_name(rows)
    assert t["ghee"]["vegan"] == "0" and t["ghee"]["vegetarian"] == "1"
    assert t["honey"]["vegan"] == "0"
    assert t["worcestershire sauce"]["vegetarian"] == "0"
    assert t["gelatin"]["vegetarian"] == "0" and t["gelatin"]["halal_concern"] == "1"
    assert t["parmesan"]["vegetarian"] == "0"
    assert t["bacon"]["pork"] == "1"
    assert t["beer"]["halal_concern"] == "1"
