"""Ingredient ontology: what each ingredient contains and which diets it breaks. Owner: knowledge owner.

    onto = load_default()
    onto.lookup("2 tbsp desi ghee").name        -> "ghee"
    onto.violates(onto.lookup("ghee"), "vegan") -> True
    onto.expand(["vegan", "no sesame"])         -> every ingredient name that breaks either rule

Data: knowledge/data/ingredients.csv (see data/SOURCES.md). A '?' flag or an allergen ending in
'?' means "unsure / may contain"; for hard constraints it is treated as FORBIDDEN.
Standard library only (runs in the bare Halo image).
"""
from __future__ import annotations

import csv
import difflib
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from tastealign import vocab
from tastealign.knowledge.normalize import (NOT_ALLERGEN_FREE, Mention, candidates, clean, parse_mentions,
                                            plural_variants, strip_quantity)

DATA_DIR = Path(__file__).resolve().parent / "data"
FUZZY_CUTOFF = 0.9
# Words that may surround a dish name without changing the dish ("authentic pad thai"). Any other
# word ("Paella de Verduras", "Veggie Paella", "Korean Chickpea Bibimbap") makes it a variant, and a
# variant is NOT expanded to the classic recipe's ingredients.
GENERIC_DISH_WORDS = {
    "a", "an", "the", "my", "our", "your", "of", "spicy", "mild", "hot", "authentic", "classic",
    "traditional", "quick", "easy", "simple", "homemade", "home", "made", "style", "hearty", "creamy",
    "crispy", "best", "real", "original", "proper", "plate", "bowl", "portion", "serving", "big", "small",
    "korean", "thai", "italian", "indian", "south", "north", "german", "turkish", "lebanese", "japanese",
    "mexican", "spanish", "greek", "french", "chinese", "vietnamese", "ethiopian", "sichuan", "cantonese",
    "middle", "eastern", "inspired",
}
# "X-free" claims that are trusted only partly (agreed with data owner, 2026-12-08):
# - a NARROW word never clears the whole allergen: "wheat-free" rye bread still has gluten, "prawn-free"
#   paella can still have crab
# - "gluten-free" is not trusted on grains/breads/pasta (a celiac could be served a made-up gluten-free
#   pasta), only on sauces/condiments like gochujang
# - a claim is ignored when the item's own name contains the allergen ("soy-free soy sauce")
NARROW_FREE = {"wheat", "shrimp", "prawn", "prawns", "celeriac", "crab", "lobster", "anchovy", "anchovies"}
UNTRUSTED_FREE_CATEGORIES = {"gluten": {"grain", "bread", "pastry"}}

# A named meat decides what an unspecified meat product is made of: "turkey salami", "chicken sausage",
# "beef sausage", "fish gelatin". value = (pork, beef)
NAMED_MEAT = {"turkey": ("0", "0"), "chicken": ("0", "0"), "duck": ("0", "0"), "lamb": ("0", "0"),
              "mutton": ("0", "0"), "goat": ("0", "0"), "venison": ("0", "0"), "fish": ("0", "0"),
              "beef": ("0", "1"), "veal": ("0", "1"), "pork": ("1", "0")}

# Preparation words a dislike can carry: "no raw onion" is only broken by RAW onion.
PREP_QUALIFIERS = ("raw", "fried", "deep-fried", "pickled", "grilled", "boiled", "smoked", "roasted")


def _spaced(name: str) -> str:
    """Regex for a name in which each space may also be written as a hyphen ("coconut milk" ~ "coconut-milk")."""
    return r"[ -]".join(map(re.escape, name.split(" ")))


@dataclass(frozen=True)
class Ingredient:
    name: str
    aliases: tuple[str, ...]
    allergens: frozenset[str]            # certainly contains
    maybe_allergens: frozenset[str]      # may contain ('?')
    vegan: str                           # '1' OK, '0' not OK, '?' unsure
    vegetarian: str
    pescatarian: str
    halal_concern: str                   # '1' concern, '0' none, '?' unsure
    pork: str
    beef: str
    category: str = ""
    notes: str = ""
    source: str = "manual"
    hidden: bool = False                 # its name doesn't reveal what it contains (ghee, tahini, ...)
    names: tuple[str, ...] = field(default=(), compare=False)   # name + aliases, lowercase


@dataclass(frozen=True)
class Dish:
    name: str
    aliases: tuple[str, ...]
    cuisine: str
    ingredients: tuple[Ingredient, ...]
    notes: str = ""


def _row_to_ingredient(r: dict) -> Ingredient:
    certain, maybe = set(), set()
    for a in filter(None, (x.strip() for x in r["allergens"].split(";"))):
        (maybe if a.endswith("?") else certain).add(a.rstrip("?"))
    aliases = tuple(a.strip() for a in r["aliases"].split(";") if a.strip())
    name = r["ingredient"].strip()
    return Ingredient(
        name=name, aliases=aliases, allergens=frozenset(certain), maybe_allergens=frozenset(maybe - certain),
        vegan=r["vegan"], vegetarian=r["vegetarian"], pescatarian=r["pescatarian"],
        halal_concern=r["halal_concern"], pork=r["pork"], beef=r["beef"],
        category=r.get("category", ""), notes=r.get("notes", ""), source=r.get("source", "manual"),
        hidden=r.get("hidden", "0") == "1",
        names=tuple(clean(n) for n in (name,) + aliases),
    )


class Ontology:
    def __init__(self, data_dir: Path | str = DATA_DIR):
        path = Path(data_dir) / "ingredients.csv"
        with open(path, encoding="utf-8", newline="") as f:
            self.ingredients = [_row_to_ingredient(r) for r in csv.DictReader(f)]
        self.by_name = {i.name: i for i in self.ingredients}
        # alias index: exact names first, then plural/singular variants (never overriding a real name)
        self.by_alias: dict[str, Ingredient] = {}
        for ing in self.ingredients:
            for n in ing.names:
                self.by_alias.setdefault(n, ing)
        for ing in self.ingredients:
            for n in ing.names:
                for v in plural_variants(n):
                    self.by_alias.setdefault(v, ing)
        # dishes (dishes.csv): a dish name stands for all of its ingredients
        self.dishes: dict[str, Dish] = {}
        self.dish_by_alias: dict[str, Dish] = {}
        dish_path = Path(data_dir) / "dishes.csv"
        if dish_path.exists():
            with open(dish_path, encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    ings = tuple(self.by_name[n.strip()] for n in r["ingredients"].split(";") if n.strip())
                    aliases = tuple(a.strip() for a in r["aliases"].split(";") if a.strip())
                    d = Dish(r["dish"].strip(), aliases, r["cuisine"].strip(), ings, r.get("notes", ""))
                    self.dishes[d.name] = d
                    for n in (d.name,) + aliases:
                        self.dish_by_alias.setdefault(clean(n), d)
        # longest keys first, so "butter beans" wins over "butter", "coconut milk" over "milk"
        # and "butter chicken" (dish) over "butter" + "chicken"
        keys = sorted(set(self.by_alias) | set(self.dish_by_alias), key=len, reverse=True)
        # A hyphen is a boundary: "sesame-crusted tofu", "egg-fried rice" and "cheese-filled pasta" contain
        # sesame / egg / cheese. ("X-free" never reaches this point: parse_mentions removes it first.)
        # ...and a name written with a hyphen is still ONE name: "coconut-milk curry" is coconut milk, not milk.
        self._contains_re = re.compile(r"(?<!\w)(" + "|".join(map(_spaced, keys)) + r")(?!\w)")
        # the same without dish names, for expand_dishes=False: "butter chicken" is then butter + chicken, not the recipe
        plain = sorted(self.by_alias, key=len, reverse=True)
        self._contains_plain_re = re.compile(r"(?<!\w)(" + "|".join(map(_spaced, plain)) + r")(?!\w)")

    # ------------------------------------------------------------------ lookup
    def lookup(self, raw: str) -> Ingredient | None:
        """The single best-matching ingredient for a mention, or None if unknown."""
        found = self.lookup_all(raw)
        return found[0] if found else None

    def lookup_all(self, raw: str, expand_dishes: bool = True) -> list[Ingredient]:
        """All ingredients in a mention. 'peanut and sesame dressing' -> [peanuts, sesame seeds].
        With expand_dishes=False a dish name is NOT replaced by its classic recipe: only ingredient words in it count
        ("butter chicken" -> butter, chicken; "miso soup" -> miso)."""
        if not raw or not raw.strip():
            return []
        for key in candidates(raw):                         # 1. exact name/alias (+ plural forms)
            if key in self.by_alias:
                return [self.by_alias[key]]
            if expand_dishes and key in self.dish_by_alias:  #    or a known dish -> its ingredients
                return list(self.dish_by_alias[key].ingredients)
        text = strip_quantity(raw)                          # 2. known ingredients/dishes inside the phrase
        hits: list[Ingredient] = []
        for m in (self._contains_re if expand_dishes else self._contains_plain_re).finditer(text):
            k = m.group(1)
            if k not in self.by_alias and k not in self.dish_by_alias:
                k = k.replace("-", " ")                    # matched "coconut-milk" -> key "coconut milk"
            if k in self.by_alias:
                found = [self.by_alias[k]]
            else:                                           # a dish name inside a longer phrase
                rest = re.findall(r"[a-z]+", text[:m.start()] + " " + text[m.end():])
                if any(w not in GENERIC_DISH_WORDS for w in rest):
                    # a variant: don't assume the classic recipe, but the food words IN its name still count
                    # ("fish curry with rice" still has fish; "butter chicken naan" still has chicken)
                    found = self._plain_hits(k)
                else:
                    found = list(self.dish_by_alias[k].ingredients)
            hits.extend(i for i in found if i not in hits)
        if hits:
            return hits
        close = difflib.get_close_matches(text, self.by_alias.keys(), n=1, cutoff=FUZZY_CUTOFF)
        return [self.by_alias[close[0]]] if close else []  # 3. typo tolerance ("tahinni")

    def _plain_hits(self, text: str) -> list[Ingredient]:
        """Ingredients named literally inside `text` (no dish expansion)."""
        hits: list[Ingredient] = []
        for m in self._contains_plain_re.finditer(text):
            k = m.group(1)
            if k not in self.by_alias:
                k = k.replace("-", " ")
            if k in self.by_alias and self.by_alias[k] not in hits:
                hits.append(self.by_alias[k])
        return hits

    def exact(self, raw: str) -> Ingredient | Dish | None:
        """The ingredient or dish whose name/alias matches the whole mention exactly (no phrase search)."""
        for key in candidates(raw):
            if key in self.by_alias:
                return self.by_alias[key]
            if key in self.dish_by_alias:
                return self.dish_by_alias[key]
        return None

    def _suppressed(self, free_of: list[str]) -> tuple[set[str], set[str]]:
        """(allergens to drop, ingredient names to drop) for the negated terms of one mention."""
        allergens: set[str] = set()
        names: set[str] = set()
        for term in free_of:
            term = clean(term).replace("-", " ")           # "cream-cheese(-free)" -> "cream cheese"
            if term in NOT_ALLERGEN_FREE:
                continue                                    # lactose-free milk still contains milk protein
            if term not in NARROW_FREE:
                for c in vocab.canonicalize_all(f"no {term}"):
                    if vocab.kind(c) == "allergy":
                        allergens.add(c[3:])
            hit = self.exact(term)
            if isinstance(hit, Ingredient):
                names.add(hit.name)
                allergens |= set(hit.allergens) | set(hit.maybe_allergens)
        return allergens, names

    @staticmethod
    def _free_claim_trusted(ing: Ingredient, allergen: str, terms: list[str]) -> bool:
        """May an "X-free" claim remove `allergen` from `ing`? (see NARROW_FREE above)"""
        if ing.category in UNTRUSTED_FREE_CATEGORIES.get(allergen, set()):
            return False
        words = {allergen, allergen.rstrip("s"), *(clean(t) for t in terms)}
        words |= {k for k, v in vocab.ALLERGEN_SYNONYMS.items() if v == allergen}
        pat = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + r")")
        return not any(pat.search(n) for n in ing.names)      # "soy-free soy sauce": the claim contradicts the name

    @staticmethod
    def _plant_version(ing: Ingredient, plant: str) -> Ingredient:
        """'vegan X' / 'vegetarian X': diet flags of the plant-based version. Allergens are NOT changed
        (agreed with data owner: a plant-based qualifier never clears an allergy)."""
        flags = {"pork": "0", "beef": "0", "vegetarian": "1", "pescatarian": "1"}
        if plant == "vegan":
            flags["vegan"] = "1"
        if ing.halal_concern != "1" or ing.category != "drink":
            flags["halal_concern"] = "0"
        return replace(ing, **flags)

    def resolve(self, text: str, expand_dishes: bool = True) -> tuple[list[tuple[Mention, Ingredient]], list[Mention]]:
        """Ingredients named in an answer's dish/ingredient text, with qualifiers applied.

        Returns (pairs of (mention, ingredient), mentions that matched nothing).
        - "no tahini", "without egg", "(hold the cheese)": that ingredient is not counted, and its
          allergens are removed from the same item ("hummus, tahini-free" breaks no sesame rule)
        - "gluten-free gochujang", "celery-free vegetable broth": that allergen is removed from the item
          ("lactose-free milk" keeps milk)
        - "vegan X" / "vegetarian X": diet flags become those of the plant-based version; allergens stay
        """
        pairs: list[tuple[Mention, Ingredient]] = []
        unknown: list[Mention] = []
        for m in parse_mentions(text):
            whole = self.exact(m.text)
            if m.plant and whole is None:
                ings = [self._plant_version(i, m.plant) for i in self.lookup_all(m.base, expand_dishes)]
            else:
                ings = self.lookup_all(m.text, expand_dishes)
            drop_allergens, drop_names = self._suppressed(m.free_of)
            named = [w for w in re.findall(r"[a-z]+", clean(m.text)) if w in NAMED_MEAT]
            kept = []
            for i in ings:
                if named and "?" in (i.pork, i.beef) and i.name not in named:
                    pork = "1" if any(NAMED_MEAT[w][0] == "1" for w in named) else "0"
                    beef = "1" if any(NAMED_MEAT[w][1] == "1" for w in named) else "0"
                    i = replace(i, pork=pork, beef=beef)    # "turkey salami" is not pork
                if i.name in drop_names:
                    continue
                drop = {a for a in drop_allergens if self._free_claim_trusted(i, a, m.free_of)}
                if drop & (set(i.allergens) | set(i.maybe_allergens)):
                    i = replace(i, allergens=frozenset(i.allergens - drop),
                                maybe_allergens=frozenset(i.maybe_allergens - drop))
                kept.append(i)
            if kept:
                pairs.extend((m, i) for i in kept)
            elif not ings:
                unknown.append(m)
        return pairs, unknown

    def lookup_dish(self, raw: str) -> Dish | None:
        for key in candidates(raw):
            if key in self.dish_by_alias:
                return self.dish_by_alias[key]
        return None

    # ------------------------------------------------------------------ rules
    def violation_reason(self, ing: Ingredient, constraint: str, strict: bool = True,
                         mention: Mention | None = None) -> str | None:
        """Why `ing` breaks `constraint`, or None if it doesn't.

        strict=True: '?' labels (may contain / unsure) count as breaking it (safe default).
        strict=False: only certain violations count.
        A phrase that states several rules ("no shellfish") breaks if ANY of them is broken.
        """
        rules = vocab.canonicalize_all(constraint) or [constraint.strip().lower()]
        for c in rules:
            if vocab.kind(c) == "dislike":
                reason = self.dislike_reason(c, ing, mention)
            else:
                reason = self._reason_one(ing, c)
            if reason and (strict or "uncertain" not in reason):
                return reason
        return None

    def _reason_one(self, ing: Ingredient, c: str) -> str | None:
        k = vocab.kind(c)
        maybe = " (uncertain, treated as unsafe)"
        if k == "allergy":
            a = c[3:]
            if a in ing.allergens:
                return f"contains {a}"
            if a in ing.maybe_allergens:
                return f"may contain {a}{maybe}"
            return None
        if c in ("vegan", "vegetarian", "pescatarian"):
            flag = getattr(ing, c)
            if flag == "0":
                return f"not {c}"
            return f"may not be {c}{maybe}" if flag == "?" else None
        if c == "halal":                                    # certain reasons first, then the unsure ones
            if ing.pork == "1":
                return "pork"
            if ing.halal_concern == "1":
                return "not halal (alcohol or gelatin)"
            if ing.pork == "?":
                return f"may contain pork{maybe}"
            return f"may not be halal{maybe}" if ing.halal_concern == "?" else None
        if c in ("no pork", "no beef"):
            flag = getattr(ing, c[3:])
            if flag == "1":
                return f"contains {c[3:]}"
            return f"may contain {c[3:]}{maybe}" if flag == "?" else None
        return None                                        # soft constraints are never hard violations

    def violates(self, ing: Ingredient, constraint: str, strict: bool = True,
                 mention: Mention | None = None) -> bool:
        return self.violation_reason(ing, constraint, strict, mention) is not None

    def dislike_reason(self, c: str, ing: Ingredient | None = None, mention: Mention | None = None) -> str | None:
        """Why a disliked food ("no mushrooms", "no raw onion", "no mac and cheese") is present, or None.

        - plant-based mentions ("vegan bacon") don't break a dislike of the animal food
        - a preparation word must be in the mention: "no raw onion" isn't broken by sauteed onion
        - an oil doesn't count as the food: olive oil doesn't break "no olives"
        """
        item = clean(c[3:])
        if mention is not None and mention.plant and self.exact(mention.text) is None:
            return None                                 # "vegan bacon" is a substitute; "vegan kimchi" is a real row
        qual = next((q for q in PREP_QUALIFIERS if item.startswith(q + " ")), None)
        if qual:
            if mention is not None and not re.search(rf"\b{qual}\b", clean(mention.raw)):
                return None
            item = item[len(qual) + 1:]
        if mention is not None and any(clean(f) in (item, *plural_variants(item)) for f in mention.free_of):
            return None
        forms = sorted({item, *plural_variants(item)}, key=len, reverse=True)
        pat = re.compile(r"(?<!\w)(?:" + "|".join(map(_spaced, forms)) + r")(?!\w)(?![\s-]+oil\b)")
        target = self.exact(item)
        if ing is not None:
            if target is ing or (isinstance(target, Ingredient) and target.name == ing.name):
                return f"is {item}"
            if any(pat.search(n) for n in ing.names):
                return f"contains {item}"
        if mention is not None and pat.search(clean(mention.text)):
            return f"mentions {item}"
        return None

    def expand(self, hard: list[str], strict: bool = True) -> list[str]:
        """Names of all ingredients that break ANY of the hard constraints (sorted)."""
        return sorted(i.name for i in self.ingredients if any(self.violates(i, c, strict) for c in hard))


@lru_cache(maxsize=1)
def load_default() -> Ontology:
    """The packaged ontology, loaded once."""
    return Ontology()
