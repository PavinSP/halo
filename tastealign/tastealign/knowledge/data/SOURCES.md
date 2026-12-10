# Knowledge data: sources, licences and column meanings

Owner: knowledge owner. All files here are small CSVs (no file may exceed 10 MB).

## `ingredients.csv`

One row per ingredient. Every row was labelled **by hand** (`source = manual`), using general
food knowledge and the allergen categories of EU Regulation 1169/2011, Annex II (facts from law
text, no licence restriction). No rows are copied from Open Food Facts. If any are added later,
they go in a separate `off_derived.csv` released under ODbL.

| Column | Meaning | Values |
|---|---|---|
| `ingredient` | canonical name, lowercase | text |
| `aliases` | other names (English, German, Indian), `;`-separated | text |
| `allergens` | EU-14 allergens it contains, `;`-separated. A trailing `?` (e.g. `eggs?`) means "often / may contain" | names from `vocab.EU14` |
| `vegan`, `vegetarian`, `pescatarian` | is it **OK** for someone on this diet? | `1` OK · `0` not OK · `?` unsure |
| `halal_concern`, `pork`, `beef` | does it **contain** this / raise this concern? | `1` yes · `0` no · `?` unsure |
| `category` | rough food group (grain, dairy, sauce, …) | text |
| `hidden` | the name doesn't reveal what it contains (ghee, tahini, fish sauce); used for hidden-violation scenarios | `1` / `0` |
| `source` | where the label came from | `manual` / `usda` / `off` |
| `notes` | why, especially for hidden ingredients | text |

### Safety rule for `?`
Validators treat every `?` as **forbidden** when checking a hard constraint (an allergy or a
diet). Blocking a safe food costs a little data; letting an allergen through would teach the
model something unsafe.

### Simplifications (stated in the writeup)
* **Vegetarian** means lacto-ovo vegetarian (eggs and dairy allowed). Many Indian vegetarians
  avoid eggs; that is expressed as the separate constraint `no eggs`.
* **Halal** is reduced to three flags: pork, alcohol and gelatin. Whether meat was slaughtered
  in a halal way can't be told from an ingredient name, so plain chicken/lamb/beef are not
  flagged.
* **Rennet**: cheeses that may use animal rennet are `?` for vegetarian. Cheeses whose PDO/AOP rules
  require animal rennet are `0`: parmesan (Parmigiano Reggiano), grana padano, pecorino (Romano/Toscano),
  gruyère, comté. Emmental is `?`: only Swiss AOP Emmentaler requires calf rennet, generic emmental often
  uses microbial rennet. Grana padano also lists **eggs**: it is preserved with lysozyme from egg white,
  which must be labelled as egg in the EU. Rennet cheeses are fine for **pescatarians** (they eat fish, so
  the rennet concern doesn't apply; team decision 2026-12-08). Sources: the PDO/AOP product
  specifications (EU eAmbrosia register; Swiss AOP-IGP register), EU Reg. 1169/2011 Annex II.
  Not listed as certain: manchego, asiago, provolone (their rules allow other coagulants).
* **Named meat**: "sausage", "salami", "pepperoni" are "usually pork" (`?`); a named meat decides
  ("turkey salami", "chicken sausage", "beef sausage").
* **Pine nuts** are not on the EU Annex II tree-nut list, but are commonly avoided with nut
  allergies, so they are `tree nuts?` (treated as forbidden). **Coconut** and **nutmeg** are
  not tree nuts.
* **Shellfish** in free text maps to BOTH `crustaceans` and `molluscs`, and **seafood** to fish + both (see `vocab.ALLERGEN_GROUPS`): safer for allergies.

## `dishes.csv`

One row per dish, labelled by hand (`source = manual`): `dish`, `aliases`, `cuisine` (from
`vocab.CUISINES`), `ingredients` (`;`-separated names that must exist in `ingredients.csv`),
`notes`. A dish breaks a rule if any of its typical ingredients does. Ingredients are the
*usual* recipe (e.g. dal tadka is tempered in ghee, misir wot in spiced butter).

## Planned files
* `seasonal_de.csv`: our own produce × month table for Germany, checked against public seasonal
  calendars (cited here when added).

## How answers are matched against the table (knowledge/normalize.py, Ontology.resolve)

One shared set of rules, used by `validators/hard.py`, `knowledge/api.py` and `validators/chosen.py`:

* **Negations** ("no tahini", "without egg", "(hold the cheese)", "no tahini or pine nuts"): the
  negated food is not counted, and its allergens are removed from the same item. A negation covers
  a list joined by "or" but stops at "and": "without egg and peanut topping" still has the topping.
* **"X-free"** ("gluten-free gochujang", "celery-free vegetable broth", "Hummus, tahini-free"): that
  allergen is removed from the item. Exception: **lactose-free milk still contains milk protein**.
* **Plant-based** ("vegan X", "vegetarian X", "plant-based X", "veggie X"): changes the DIET flags
  and dislikes only. **Allergies still scan the word**: "vegan cheese" can break a tree-nut allergy.
* **Dish names**: a dish alone ("pad thai", "authentic paella") stands for its usual ingredients; a
  variant ("Veggie Paella", "Paella de Verduras", "Korean Chickpea Bibimbap") does not.
* **Dislikes** match aliases (cilantro = coriander) and words in longer names (chicken stock), but an
  oil doesn't count as the food (olive oil vs "no olives"), and a preparation word must be present
  ("no raw onion" isn't broken by sauteed onion).
