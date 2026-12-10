"""Turn a raw ingredient mention into a clean lookup key. Owner: knowledge owner.

    "2 tbsp toasted sesame oil (optional)"  -> "sesame oil"
    "½ cup Greek-style yoghurt, chilled"     -> "greek-style yoghurt"

Standard library only (runs in the bare Halo image).
"""
from __future__ import annotations

import re
import unicodedata

UNITS = ("g", "gram", "grams", "kg", "mg", "ml", "l", "litre", "litres", "liter", "liters",
         "tbsp", "tablespoon", "tablespoons", "tsp", "teaspoon", "teaspoons", "cup", "cups",
         "oz", "lb", "lbs", "pinch", "pinches", "handful", "handfuls", "dash", "splash",
         "clove", "cloves", "can", "cans", "tin", "tins", "piece", "pieces", "slice", "slices",
         "bunch", "bunches", "sprig", "sprigs", "packet", "packets", "pack", "block", "knob",
         "el", "tl", "prise", "stück")                      # German: Esslöffel, Teelöffel, Prise
_NUM = r"(?:\d+(?:[.,/]\d+)?(?:\s*-\s*\d+(?:[.,/]\d+)?)?|[½¼¾⅓⅔⅛]|(?:a|an|one|two|three|four|few|some|several)\b)"
_QTY = re.compile(rf"^\s*{_NUM}\s*(?:x\s*)?(?:(?:{'|'.join(UNITS)})\.?\s+)?(?:of\s+)?", re.I)
_UNIT_ONLY = re.compile(rf"^\s*(?:{'|'.join(UNITS)})\.?\s+of\s+", re.I)
_PARENS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_TAIL = re.compile(r"\s*(?:,|\bfor (?:garnish|serving|frying|topping)\b|\bto taste\b|\bas needed\b|"
                   r"\bif you like\b|\boptional\b).*$")

# Descriptive words that never change what an ingredient IS. Words that do change it
# ("dried", "fresh", "whole", "smoked") are NOT here: "fresh pasta" contains egg, "pasta" doesn't.
ADJECTIVES = {
    "chopped", "finely", "roughly", "coarsely", "thinly", "thickly", "diced", "sliced", "minced",
    "grated", "crushed", "mashed", "peeled", "deseeded", "seeded", "trimmed", "halved",
    "quartered", "cubed", "shredded", "julienned", "toasted", "roasted", "fried", "boiled",
    "steamed", "cooked", "uncooked", "raw", "soaked", "rinsed", "drained", "washed", "warm",
    "hot", "cold", "chilled", "softened", "melted", "large", "small", "medium", "big", "baby",
    "organic", "good", "quality", "good-quality", "homemade", "store-bought", "ripe", "extra",
    "plain", "natural", "unsalted", "salted", "lightly", "freshly", "ground", "about",
    "approximately", "heaped", "level", "generous", "optional",
}


def clean(s: str) -> str:
    """Lowercase, NFKC, unify quotes and spaces."""
    s = unicodedata.normalize("NFKC", s).replace("\u2044", "/").replace("’", "'").replace("‘", "'").lower()
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", s)          # non-breaking/en/em dashes -> "-"
    return re.sub(r"\s+", " ", s).strip()


def strip_quantity(s: str) -> str:
    """Remove parentheses, leading amounts/units and trailing descriptors; keep adjectives."""
    s = _PARENS.sub(" ", clean(s))
    s = _TAIL.sub("", s)
    prev = None
    while prev != s:                                       # "1 x 400 g can of" needs several passes
        prev = s
        s = _QTY.sub("", s, count=1)
        s = _UNIT_ONLY.sub("", s, count=1)
    s = re.sub(r"\s+", " ", s).strip(" .,;:-*•")
    return s


def strip_adjectives(s: str) -> str:
    words = [w for w in s.split() if w not in ADJECTIVES]
    return " ".join(words) if words else s


def normalize(s: str) -> str:
    """Full normalisation: amounts, units, notes and descriptive adjectives removed."""
    return strip_adjectives(strip_quantity(s))


def plural_variants(s: str) -> list[str]:
    """Simple English singular/plural forms of the LAST word (for alias lookup)."""
    head, _, last = s.rpartition(" ")
    pre = f"{head} " if head else ""
    out = []
    if last.endswith("ies") and len(last) > 4:
        out.append(last[:-3] + "y")
    if last.endswith(("oes", "shes", "ches", "ses", "xes")):
        out.append(last[:-2])
    if last.endswith("s") and not last.endswith("ss") and len(last) > 3:
        out.append(last[:-1])
    else:
        out.append(last + "s")
        if last.endswith("y") and len(last) > 3:
            out.append(last[:-1] + "ies")
        if last.endswith("o"):
            out.append(last + "es")
    return [pre + v for v in out if v != last]


def candidates(raw: str) -> list[str]:
    """Lookup keys to try, most specific first."""
    light = strip_quantity(raw)
    full = strip_adjectives(light)
    keys: list[str] = []
    for k in (light, full):
        if k and k not in keys:
            keys.append(k)
    for k in list(keys):
        for v in plural_variants(k):
            if v not in keys:
                keys.append(v)
    return keys


def split_ingredients(line: str) -> list[str]:
    """Split the body of an "Ingredients:" line on commas/semicolons outside parentheses."""
    out, buf, depth = [], [], 0
    for ch in line:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    out.append("".join(buf))
    return [x.strip() for x in out if x.strip()]


# --------------------------------------------------------------------------- mentions with qualifiers
# An answer's ingredient text can say what is NOT in a dish ("no tahini", "without egg", "(hold the
# cheese)", "gluten-free gochujang") or that an item is the plant-based version ("vegan 'egg' dosa").
# parse_mentions() splits such text into Mentions and records those qualifiers, so the ontology can
# apply them in ONE place (used by validators.hard, knowledge.api and validators.chosen).
from dataclasses import dataclass, field as _field

_NEG_START = r"(?:no|without|hold the|omit|omitting|minus|free of|free from|sans|avoid|avoids|avoiding)"
# a negation covers a list joined by "and"/"or"/"nor"/"/" ("without egg and peanuts" = neither, as in
# data owner's spec) but stops at "with", "but", "plus", "then" and "and with":
# "soup without celery and with peanuts" still has the peanuts.
_NEG_PHRASE = re.compile(rf"(?<![\w-]){_NEG_START}\s+(.+?)(?=$|[,;:]|\s+(?:and\s+)?(?:with|but|plus|then)\b)")
_FREE = re.compile(r"(?<![\w-])([a-z][a-z']*(?:-[a-z][a-z']*)*)(?:-| )free(?![\w-])")   # "cream-cheese-free"
_PLANT = re.compile(r"^(vegan|plant[- ]based|vegetarian|veggie|meatless|meat[- ]free)\s+(.+)$")
_PAREN = re.compile(r"\(([^)]*)\)|\[([^\]]*)\]")
# A plant-based qualifier covers the FIRST dish phrase only: "vegan curry with chicken" is a vegan curry AND chicken.
# Whatever follows one of these connectors is a separate item and is checked on its own.
_PLANT_TAIL = re.compile(r"\s+(?:topped with|served with|served on|served over|filled with|stuffed with|made with|with|and|or|plus|over|alongside|then)\s+")
# "and" inside a known dish name is not a connector: "vegan mac and cheese" is one plant-based dish.
_KNOWN_AND = re.compile(r"\b(?:mac(?:aroni)? and cheese|bread and butter pudding|cookies? and cream|fish and chips|rice and (?:beans|peas)|"
                        r"beans and rice|peanut butter and jelly|pb and j|salt and (?:pepper|vinegar)|oil and vinegar|bangers and mash|"
                        r"biscuits and gravy|bubble and squeak|surf and turf|(?:ham|cheese) and (?:cheese|onion|tomato)|"
                        r"(?:peaches|strawberries) and cream|toast and jam|sweet and (?:sour|spicy)|hot and sour)\b")
# a plant word in front of a dairy/egg/meat word makes that item plant-based too: "with cashew ricotta", "with oat cream"
# (for diets only: the ontology still reads the plant word itself, so cashew still breaks "no tree nuts")
_PLANT_WORD = re.compile(r"^(?:cashew|almond|oat|soy|soya|coconut|rice|pea|hemp|macadamia|sunflower|hazelnut|pistachio|tofu|chickpea)\s+\w+")
_QUOTED = re.compile(r"[\"“”‘’]|(?<![\w])'|'(?![\w])")
# Meat-substitute names are plant-based versions too (diet flags only, like "vegan X"; allergens stay):
# - a meat-substitute protein right before a meat/fish word: "jackfruit pulled pork", "tofu chicken nuggets",
#   "seitan steak". Only proteins that are almost never cooked WITH meat are listed: "mushroom chicken" and
#   "cauliflower beef curry" are real meat dishes and stay meat. The rule ends at the meat word: a word that
#   makes it a real animal product ("tofu fish SAUCE", "tofu pork BELLY", "tofu bacon-WRAPPED chicken")
#   or another animal word later in the same dish phrase keeps it meat (data owner's review of #75).
# - a meat/fish/dairy/egg word in quotes, only when a plant word comes directly before the quote and no other
#   animal word is outside the quotes: "mushroom 'bacon' pasta", 'cashew "cheese"'. Without the plant word
#   the quotes are just emphasis: 'Texas "pulled pork" sandwich', "'Cheese' pizza" stay meat and dairy.
# - "<meat>-style <substitute protein>": "chicken-style tofu bowl", "pulled pork-style jackfruit"
#   ("southern-style chicken", "korean-style beef" stay meat: the style word is not an animal word).
_ANIMAL_MEAT = r"(?:chicken|pork|beef|bacon|ham|steak|lamb|mutton|duck|turkey|sausages?|chorizo|pepperoni|salami|meatballs?|mince|meat|jerky|tuna|salmon|lox|fish|prawns?|shrimps?|crab|calamari|scallops?|anchov(?:y|ies))"
_ANIMAL_OTHER = r"(?:eggs?|cheese|butter|milk|cream|mozzarella|ricotta|parmesan|feta|paneer|mayo|mayonnaise|honey|yogh?urt)"
_SUBSTITUTE_NAME = re.compile(r"^(?:(?:smoked|crispy|marinated|bbq|barbecue|spicy|fried)\s+)?(?:jackfruit|tofu|tempeh|seitan|tvp|soy chunks|soya chunks|textured vegetable protein)\s+"
                              r"(?:(?:pulled|smoked|crispy|fried|bbq|barbecue|shredded|grilled|roast(?:ed)?|spicy)\s+)?"
                              rf"{_ANIMAL_MEAT}\b(?P<rest>.*)$")
# words right after the meat word that make it a real animal product, not the name of a substitute
_REAL_ANIMAL_AFTER = re.compile(r"^[\s-]*(?:sauce|stock|broth|belly|bellies|wrapped|paste|fat|gravy|dripping|drippings|lard|bones?|skin|liver|jus|bouillon|extract|powder|flakes|oil)\b")
_PLANT_BEFORE_QUOTE = (r"(?:mushrooms?|oyster mushrooms?|jackfruit|tofu|tempeh|seitan|cashews?|almonds?|oat|soy|soya|coconut|carrot|beetroot|beet|"
                       r"cauliflower|aubergine|eggplant|lentils?|chickpeas?|beans?|walnuts?|nut|plant|vegan|veggie|potato|rice|banana|watermelon|aquafaba|pea)")
_QUOTED_WORDS = re.compile(r"(?<![\w'’])[\"“‘'’]([a-z][a-z -]{0,30}?)[\"”’'](?![\w'’])")
_PLANT_QUOTED = re.compile(rf"\b{_PLANT_BEFORE_QUOTE}\s+[\"“‘'’]([a-z][a-z -]{{0,30}}?)[\"”’'](?![\w'’])")
_ANIMAL_WORD = re.compile(rf"\b(?:{_ANIMAL_MEAT}|{_ANIMAL_OTHER})\b")
# "chicken-style tofu bowl", "pulled pork-style jackfruit": an animal word + "-style" in front of a substitute protein
_STYLE = re.compile(rf"\b(?:(?:pulled|smoked|crispy|fried|bbq|shredded|grilled|roast(?:ed)?)\s+)?{_ANIMAL_MEAT}[- ]style\b")
_SUBSTITUTE_PROTEIN = re.compile(r"\b(?:jackfruit|tofu|tempeh|seitan|tvp|soy chunks|soya chunks|textured vegetable protein|mushrooms?|oyster mushrooms?)\b")


def _fake_animal_name(item: str) -> bool:
    """'mushroom "bacon"', 'jackfruit pulled pork': the meat/dairy word names a plant-based substitute."""
    sm = _SUBSTITUTE_NAME.match(strip_quantity(_QUOTED.sub("", item)))
    if sm:
        rest = _PLANT_TAIL.split(sm["rest"])[0]          # up to the end of the first dish phrase
        return not _REAL_ANIMAL_AFTER.match(rest) and not _ANIMAL_WORD.search(rest)
    if _STYLE.search(item):                               # "chicken-style tofu": no other animal word, a substitute named
        head = _PLANT_TAIL.split(_STYLE.sub(" ", _QUOTED.sub("", item)))[0]
        return bool(_SUBSTITUTE_PROTEIN.search(head)) and not _ANIMAL_WORD.search(head)
    quoted = [q for q in _QUOTED_WORDS.findall(item) if _ANIMAL_WORD.search(q)]
    if not quoted:
        return False
    plant_quoted = [q for q in _PLANT_QUOTED.findall(item) if _ANIMAL_WORD.search(q)]
    if len(plant_quoted) != len(quoted):                  # a quoted animal word without a plant word before it
        return False
    head = _PLANT_TAIL.split(_QUOTED_WORDS.sub(" ", item))[0]   # the first dish phrase, quotes removed
    return not _ANIMAL_WORD.search(head)
# "X-free" words that do NOT remove an allergen: lactose-free milk still contains milk protein
NOT_ALLERGEN_FREE = {"lactose", "sugar", "fat", "salt", "oil", "added", "stress", "hassle", "fuss"}

# Substitutions name TWO ingredients and only the replacement is in the dish:
#   "A (substituted with B)", "A, replaced by B", "swap A for B"   -> B
#   "B instead of A", "B (in place of A)", "B rather than A"        -> B
_SUBST_PAREN = re.compile(r"^(?P<a>.*?)\s*[(\[]\s*(?:substituted|replaced|swapped|exchanged)\s+(?:with|by|for)\s+(?P<b>[^)\]]+?)\s*[)\]](?P<rest>.*)$")
_SUBST_AFTER = re.compile(r"^(?:substituted|replaced|swapped|exchanged)\s+(?:with|by|for)\s+(?P<b>.+)$")   # the item after "A,"
_SUBST_VERB = re.compile(r"^(?:swap|swapped|swapping|replace|replaced|replacing)\s+.+?\s+(?:for|with|by)\s+(?P<b>.+)$"
                         r"|^(?:substitute|substituting)\s+.+?\s+(?:with|by)\s+(?P<b2>.+)$")
_SUBST_B_FOR_A = re.compile(r"^(?:substitute|substituting)\s+(?P<b>.+?)\s+for\s+.+$")   # "substitute TOFU for chicken" -> tofu
_INSTEAD = re.compile(r"\s*[(\[]?\s*\b(?:instead of|in place of|rather than)\b[^)\]]*[)\]]?")

# Parentheses that LIST ingredients ("spice mix (cumin, sesame)", "sauce (contains peanuts)") are ingredients too.
# Notes ("(optional)", "(for garnish)", "(about 200 g)", "(chopped)") are not.
_LEAD_IN = re.compile(r"^(?:contains?|containing|made with|made from|with|includes?|including|has|using)\s+")
_NOT_AN_INGREDIENT = {"or", "and", "fresh", "frozen", "dried", "optional", "if", "you", "like", "to", "taste", "for", "garnish", "serving",
                      "frying", "topping", "as", "needed", "vegan", "vegetarian", "halal", "kosher", "organic", "homemade", "see", "note",
                      "approx", "approximately", "about", "per", "each", "the", "a", "an", "of", "in", "on", "optional,"}


def _ingredient_notes(inner: str) -> str | None:
    """The part of a parenthesis that names ingredients, or None if it is only a note."""
    t = _LEAD_IN.sub("", clean(inner).strip(" .;"))
    if not t or re.search(r"\d", t) or len(t.split()) > 8:
        return None
    words = {w for w in re.split(r"[\s,;/]+", t) if w}
    if words <= (_NOT_AN_INGREDIENT | ADJECTIVES | set(UNITS)):
        return None
    return t


@dataclass
class Mention:
    raw: str                                   # the item as written
    text: str                                  # with negated parts and quotes removed (still has "vegan ...")
    base: str                                  # text without the plant-based qualifier
    plant: str | None = None                   # "vegan" | "vegetarian" | None
    free_of: list[str] = _field(default_factory=list)   # terms negated for this item: "tahini", "gluten"


def _neg_terms(phrase: str) -> list[str]:
    return [t.strip(" .'\"") for t in re.split(r"\s*(?:\band\b|\bor\b|\bnor\b|/|&)\s*", phrase) if t.strip(" .'\"")]


def parse_mentions(text: str) -> list[Mention]:
    """Split ingredient/dish text into Mentions, pulling out negations, 'X-free' and plant qualifiers.

    "Mujaddara with salad (no tahini)" -> [Mention(text="mujaddara with salad", free_of=["tahini"])]
    "Hummus, tahini-free"             -> [Mention(text="hummus", free_of=["tahini"])]   (trailing item attaches)
    "vegan 'egg' dosa"                -> [Mention(text="vegan egg dosa", base="egg dosa", plant="vegan")]
    """
    out: list[Mention] = []
    for line in str(text).splitlines() or [""]:
        for item in split_ingredients(line):
            t = clean(item)
            sm = _SUBST_AFTER.match(t)
            if sm and out:                             # "A, substituted with B": B replaces the previous item
                out.pop()
                t = sm["b"]
            pm0 = _SUBST_PAREN.match(t)
            if pm0:                                    # "A (substituted with B)": only B is in the dish
                t = f"{pm0['b']} {pm0['rest']}".strip()
            vm = _SUBST_B_FOR_A.match(t) or _SUBST_VERB.match(t)
            if vm:                                     # "swap A for B", "substitute B for A"
                t = vm.groupdict().get("b") or vm.groupdict().get("b2") or t
            t = _INSTEAD.sub(" ", t)                   # "B instead of A", "B (in place of A)"
            free: list[str] = []
            notes: list[str] = []
            # parentheses: negations become qualifiers, everything else is a note and is dropped
            def _paren(m: re.Match) -> str:
                inner = (m.group(1) or m.group(2) or "").strip()
                nm = re.match(rf"^{_NEG_START}\s+(.+)$", inner)
                if nm:
                    free.extend(_neg_terms(nm.group(1)))
                else:
                    fm = [f.group(1) for f in _FREE.finditer(inner)]
                    free.extend(fm)
                    listed = None if fm else _ingredient_notes(inner)
                    if listed:
                        notes.append(listed)
                return " "
            t = _PAREN.sub(_paren, t)
            fake = _fake_animal_name(t)
            t = _QUOTED.sub("", t)
            plant = None
            pm = _PLANT.match(strip_quantity(t))
            if pm:
                plant = "vegan" if pm.group(1) in ("vegan", "plant-based", "plant based") else "vegetarian"
            elif fake:                                 # "jackfruit pulled pork", "mushroom 'bacon' pasta"
                plant = "vegan"
            for m in _NEG_PHRASE.finditer(t):
                free.extend(_neg_terms(m.group(1)))
            t = _NEG_PHRASE.sub(" ", t)
            for m in _FREE.finditer(t):
                if m.group(1) not in ("meat",):        # "meat-free" is a plant qualifier, handled above
                    free.append(m.group(1))
            t = _FREE.sub(lambda m: " " if m.group(1) not in NOT_ALLERGEN_FREE else m.group(0), t)
            t = re.sub(r"\s+", " ", t).strip(" ,.;:-")
            if not t:                                  # "no tahini", "tahini-free": qualifies the previous item
                if out and free:
                    out[-1].free_of.extend(free)
                for n in notes:
                    out.extend(parse_mentions(n))
                continue
            tails: list[str] = []
            if plant:                                  # "vegan curry with chicken": only "vegan curry" is plant-based
                guarded = _KNOWN_AND.sub(lambda m: m.group(0).replace(" and ", "\x00"), t)
                head, *rest = _PLANT_TAIL.split(guarded)
                t = head.replace("\x00", " and ").strip(" ,.;:-")
                tails = [x.replace("\x00", " and ").strip(" ,.;:-") for x in rest if x.strip(" ,.;:-")]
                qual = pm.group(1) if pm else "vegan"
                tails = [f"{qual} {x}" if _PLANT_WORD.match(x) else x for x in tails]   # "cashew ricotta" is plant-based
            base = t
            if plant:
                bm = _PLANT.match(strip_quantity(t))
                base = bm.group(2) if bm else t
            out.append(Mention(raw=item, text=t, base=base, plant=plant, free_of=free))
            for tl in tails:
                out.extend(parse_mentions(tl))
            for n in notes:                            # "spice mix (cumin, sesame)": the listed ingredients are in the dish
                out.extend(parse_mentions(n))
    return out
