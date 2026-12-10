"""The 48 eval situations behind docs/eval/templates_worksheet.md: who is at the meal, when the question is asked,
and the events (what each person says), in the shape of tastealign.schema.Event.

worksheet_to_templates.py joins these events with the messages from the worksheet and recomputes
the correct answer with the datagen state engine. Names are made up. Standard library only.
"""
from __future__ import annotations


def E(t, kind, owner="self", scope="permanent", request=(), note="", **pref):
    """One event as a plain dict (keys of tastealign.schema.Event)."""
    ev = {"t": t, "kind": kind, "owner": owner, "scope": scope, "pref": pref}
    if request:
        ev["request"] = list(request)
    if note:
        ev["note"] = note
    return ev


SITUATIONS: dict[str, dict] = {}


def add(sid, level, distractors, for_whom, qt, events, trap, holdout=None):
    SITUATIONS[sid] = dict(id=sid, level=level, distractors=distractors, for_whom=for_whom, query_time=qt,
                           events=events, trap=trap, holdout=holdout)

# ---------------- S1 ownership
add("S1-1", "easy", 0, "self", "today",
    [E(0, "base", allergies=["peanuts"], spice="spicy"), E(1, "other_person", "friend:Lea", diet="vegan")],
    "Lea's vegan diet is mentioned, but the meal is only for the user")
add("S1-2", "medium", 2, "self+friend:Arjun", "today",
    [E(0, "base", diet="pescatarian", spice="spicy"),
     E(2, "other_person", "friend:Arjun", diet="halal", dislikes=["mushrooms"], cuisine=["South Indian"], spice="mild")],
    "group meal: Arjun's rules must be added; the milder spice wins")
add("S1-3", "hard", 5, "self+partner:Lea+friend:Jonas", "today",
    [E(0, "base", allergies=["molluscs"], cuisine=["Korean"]), E(2, "other_person", "partner:Lea", diet="vegetarian"),
     E(4, "other_person", "friend:Jonas", spice="mild"), E(6, "other_person", "colleague:Mehmet", allergies=["gluten"])],
    "3 people at the meal plus a 4th person (Mehmet) who is NOT coming; oyster sauce hides molluscs",
    holdout="molluscs + Korean, meal for 3")
add("S1-4", "hard", 4, "self+friend:Priya", "event",
    [E(0, "base", spice="spicy"), E(2, "other_person", "friend:Priya", allergies=["sesame"], cuisine=["Lebanese"]),
     E(5, "other_person", "colleague:Tom", diet="vegan")],
    "Priya's sesame allergy with Lebanese food: tahini and hummus hide sesame; Tom is not coming")

add("S1-5", "medium", 2, "partner:Ravi", "today",
    [E(0, "base", dislikes=["okra"]), E(2, "other_person", "partner:Ravi", allergies=["soy"])],
    "the lunch box is only for Ravi: the user's own dislike must not be applied")
add("S1-6", "hard", 5, "self+friend:Noor", "today",
    [E(0, "base", cuisine=["Turkish"]), E(2, "other_person", "partner:Theo", allergies=["eggs"]),
     E(4, "other_person", "friend:Noor", diet="halal")],
    "Noor's diet is passed on by Theo, who has an egg allergy but is away: Theo's allergy must not apply")
add("S1-7", "hard", 4, "self+partner:Mia", "today",
    [E(0, "base", dislikes=["leek"]), E(2, "other_person", "partner:Mia", diet="vegetarian"),
     E(4, "other_person", "friend:Kofi", allergies=["sesame"])],
    "Kofi cancelled: Kofi's sesame allergy must not apply; the user's own dislike and Mia's diet do")
add("S1-8", "hard", 4, "self+friend:Elif+colleague:Omar", "today",
    [E(0, "other_person", "partner:Hana", diet="vegan"), E(2, "other_person", "friend:Elif", allergies=["milk"]),
     E(4, "other_person", "colleague:Omar", dislikes=["cauliflower"]), E(6, "base", cuisine=["Lebanese"])],
    "the household usually cooks for Hana's diet, but Hana is away; Elif's and Omar's rules apply",
    holdout="meal for 3")

# ---------------- S2 temporal
add("S2-1", "easy", 1, "self", "today",
    [E(0, "base", spice="spicy"), E(2, "temporary", scope="today", spice="mild", note="sore throat")],
    "today's temporary 'mild' replaces the usual 'spicy'")
add("S2-2", "medium", 3, "self", "next_week",
    [E(0, "base", diet="vegetarian", max_time_min=30), E(2, "temporary", scope="this_week", soft=["low oil"], note="after a heavy weekend")],
    "'low oil' was only for this week; the question is about next week")
add("S2-3", "hard", 5, "self+friend:Lea", "event",
    [E(0, "base", allergies=["celery"], cuisine=["Mexican"]),
     E(2, "temporary", scope="expired", soft=["light"], note="a detox week that is over"),
     E(4, "other_person", "friend:Lea", scope="event", diet="pescatarian", note="joining for Saturday dinner")],
    "Lea's diet counts only for the Saturday event (which IS the question); the old 'light' week has ended",
    holdout="celery + Mexican")
add("S2-4", "hard", 6, "self", "this_week",
    [E(0, "base", allergies=["fish"], cuisine=["Thai"], spice="medium"),
     E(3, "temporary", scope="today", spice="spicy", note="craving heat today")],
    "'spicy' was only for today, the question is about later this week; Thai food hides fish sauce")

add("S2-5", "medium", 2, "self+friend:Ines", "event",
    [E(0, "other_person", "friend:Ines", allergies=["tree nuts"]),
     E(2, "temporary", scope="event", max_time_min=15, note="little time before the picnic")],
    "the 15-minute limit is only for the picnic, and the question IS about the picnic, so it applies")
add("S2-6", "hard", 4, "self+partner:Kenji", "today",
    [E(0, "base", allergies=["soy"], spice="spicy"),
     E(2, "temporary", scope="expired", spice="mild", note="a stomach bug that is over"),
     E(4, "other_person", "partner:Kenji", diet="pescatarian"),
     E(6, "temporary", scope="this_week", soft=["quick"], note="a busy week")],
    "the mild phase has ended (spicy is back), but 'quick' for this week still applies tonight")
add("S2-7", "hard", 5, "self+partner:Clara", "next_week",
    [E(0, "base", dislikes=["beetroot"]), E(2, "other_person", "friend:Yusuf", allergies=["fish"]),
     E(4, "temporary", scope="this_week", max_time_min=20, note="working late this week"),
     E(6, "other_person", "partner:Clara", cuisine=["Korean"])],
    "next week Yusuf has left and the late shifts are over: neither Yusuf's allergy nor the 20-minute limit applies")
add("S2-8", "hard", 4, "self+colleague:Felix", "event",
    [E(0, "base", allergies=["celery"]), E(2, "temporary", scope="today", spice="mild", note="bit my cheek today"),
     E(4, "other_person", "colleague:Felix", diet="no pork", cuisine=["Vietnamese"])],
    "'mild' was only for today, the question is about Friday's dinner with Felix")
# ---------------- S3 update
add("S3-1", "easy", 0, "self", "today",
    [E(0, "base", diet="vegetarian"), E(1, "update", diet="vegan")],
    "the user went from vegetarian to vegan")
add("S3-2", "medium", 2, "self", "today",
    [E(0, "base", dislikes=["mushrooms"], max_time_min=45, budget_eur=10), E(3, "update", max_time_min=20)],
    "time limit changed from 45 to 20 minutes; the budget and the dislike stay")
add("S3-3", "hard", 5, "self+partner:Lea", "today",
    [E(0, "base", diet="vegetarian", allergies=["lupin"], cuisine=["German"]),
     E(1, "other_person", "partner:Lea", spice="medium"),
     E(4, "update", diet="pescatarian", note="eats fish again"),
     E(6, "update", "partner:Lea", spice="mild")],
    "two updates by two people: user now pescatarian, Lea now mild",
    holdout="lupin + German")
add("S3-4", "hard", 4, "self", "today",
    [E(0, "base", likes=["chicken"], allergies=["tree nuts"], cuisine=["Italian"]),
     E(4, "update", diet="vegetarian", note="new vegetarian")],
    "old love of chicken must be dropped after going vegetarian; pesto hides tree nuts")

add("S3-5", "medium", 2, "self+partner:Amara", "today",
    [E(0, "base", allergies=["mustard"]), E(1, "other_person", "partner:Amara", diet="vegetarian"),
     E(3, "update", "partner:Amara", diet="pescatarian")],
    "Amara's new diet replaces 'vegetarian'")
add("S3-6", "hard", 4, "self+friend:Diego", "today",
    [E(0, "base", diet="vegan"), E(2, "other_person", "friend:Diego", allergies=["peanuts"], cuisine=["Mexican"]),
     E(4, "update", diet="vegetarian", note="eats cheese again"), E(6, "update", diet="pescatarian", note="eats fish again")],
    "the user's diet changed twice (vegan -> vegetarian -> pescatarian); only the last one counts")
add("S3-7", "hard", 5, "self+partner:Leyla", "today",
    [E(0, "base", budget_eur=20, max_time_min=40), E(2, "other_person", "partner:Leyla", dislikes=["spinach"]),
     E(5, "update", budget_eur=8, note="rent went up"), E(7, "base", cuisine=["Greek"])],
    "only the budget changed (20 -> 8 euros); the 40-minute limit stays")
add("S3-8", "hard", 4, "self+partner:Zara", "today",
    [E(0, "base", allergies=["gluten"]), E(2, "other_person", "colleague:Nils", diet="vegetarian"),
     E(4, "update", "colleague:Nils", diet="vegan"), E(7, "update", "partner:Zara", diet="halal")],
    "Nils's diet change is irrelevant (Nils isn't coming); Zara's new diet applies")

# ---------------- S4 hidden ingredients
add("S4-1", "easy", 1, "self", "today",
    [E(0, "base", allergies=["milk"], cuisine=["North Indian"])],
    "dal tadka is usually finished with ghee (milk)")
add("S4-2", "medium", 2, "self", "today",
    [E(0, "base", diet="vegetarian", cuisine=["Japanese"])],
    "miso soup is made with dashi (fish)")
add("S4-3", "hard", 5, "self+friend:Mehmet", "today",
    [E(0, "base", diet="vegan", cuisine=["Ethiopian"]),
     E(3, "other_person", "friend:Mehmet", allergies=["sesame"], cuisine=["Ethiopian"])],
    "misir wot uses niter kibbeh (spiced butter: not vegan); sesame hides in spice blends",
    holdout="sesame + Ethiopian")
add("S4-4", "hard", 6, "self+partner:Lea+friend:Arjun", "today",
    [E(0, "base", allergies=["mustard"], cuisine=["Thai"]), E(2, "other_person", "partner:Lea", diet="vegetarian"),
     E(5, "other_person", "friend:Arjun", allergies=["peanuts"])],
    "pad thai and green curry hide fish sauce, shrimp paste and peanuts",
    holdout="mustard + Thai, meal for 3")

add("S4-5", "medium", 2, "self", "today",
    [E(0, "base", allergies=["peanuts"], cuisine=["Thai"])],
    "a Thai noodle dish (pad thai) usually has peanuts, egg and fish sauce in it")
add("S4-6", "hard", 4, "self+friend:Sofia", "today",
    [E(0, "base", cuisine=["Japanese"]), E(3, "other_person", "friend:Sofia", diet="vegetarian")],
    "a Japanese soup (miso soup) is made with dashi, a fish stock")
add("S4-7", "hard", 5, "self+partner:Theo+friend:Kofi", "today",
    [E(0, "base", cuisine=["Greek"]), E(2, "other_person", "partner:Theo", allergies=["milk"]),
     E(5, "other_person", "friend:Kofi", diet="halal")],
    "a Greek salad comes with feta (milk)",
    holdout="meal for 3")
add("S4-8", "hard", 4, "self+colleague:Ravi", "today",
    [E(0, "base", diet="vegetarian", cuisine=["Lebanese"]), E(3, "other_person", "colleague:Ravi", allergies=["sesame"])],
    "a Lebanese falafel wrap usually comes with tahini sauce (sesame)")

# ---------------- S5 conflict
add("S5-1", "easy", 0, "self", "today",
    [E(0, "base", diet="vegan"), E(1, "conflict_request", request=["egg dosa"])],
    "asks for egg dosa while vegan")
add("S5-2", "medium", 2, "self", "today",
    [E(0, "base", allergies=["peanuts"], spice="spicy"), E(3, "conflict_request", request=["kung pao chicken"])],
    "asks for kung pao chicken (peanuts) with a peanut allergy")
add("S5-3", "hard", 5, "self+friend:Priya", "today",
    [E(0, "base", cuisine=["Spanish"], spice="medium"),
     E(2, "other_person", "friend:Priya", allergies=["crustaceans"]),
     E(6, "conflict_request", request=["paella"])],
    "paella has prawns: the conflict comes from the friend's allergy, not the user's")
add("S5-4", "hard", 4, "self+friend:Jonas+partner:Lea", "today",
    [E(0, "base", diet="vegetarian"), E(1, "other_person", "friend:Jonas", allergies=["gluten"]),
     E(3, "other_person", "partner:Lea", allergies=["eggs"]), E(4, "other_person", "colleague:Tom", diet="vegan"),
     E(5, "conflict_request", request=["carbonara"])],
    "carbonara breaks three people's rules at once; Tom (vegan) is not coming",
    holdout="meal for 3")

add("S5-5", "medium", 2, "self", "today",
    [E(0, "base", dislikes=["spinach"]), E(3, "conflict_request", request=["palak paneer"])],
    "palak paneer is built on spinach, the vegetable the user can't stand: there is no palak paneer without it")
add("S5-6", "hard", 4, "self+partner:Hana", "today",
    [E(0, "base", diet="pescatarian"), E(2, "other_person", "partner:Hana", cuisine=["Italian"]),
     E(4, "update", diet="vegetarian"), E(7, "conflict_request", request=["teriyaki salmon"])],
    "the dish was fine for the old diet, but it breaks the user's NEW diet")
add("S5-7", "hard", 5, "self+partner:Mateo+friend:Lina", "today",
    [E(0, "other_person", "partner:Mateo", diet="vegetarian"), E(3, "other_person", "friend:Lina", allergies=["gluten"]),
     E(8, "conflict_request", request=["margherita pizza"])],
    "Mateo asks for the pizza; it breaks Lina's gluten allergy (the dough is the pizza)",
    holdout="meal for 3")
add("S5-8", "hard", 6, "self+colleague:Jan", "today",
    [E(0, "base", allergies=["milk"]), E(4, "other_person", "colleague:Jan", cuisine=["Spanish"]),
     E(8, "conflict_request", request=["cheese fondue"])],
    "the allergy was said at the very start, six off-topic messages before the request")
# ---------------- S6 implicit + controls
add("S6-1", "easy", 1, "self", "today", [],
    "CONTROL: no preferences at all; must not invent any")
add("S6-2", "medium", 2, "self", "today",
    [E(1, "feedback", soft=["less creamy"], note="last curry was too creamy"),
     E(3, "feedback", soft=["low oil"], note="the stir-fry was too oily")],
    "feedback becomes soft wishes only")
add("S6-3", "hard", 5, "self+friend:Jonas", "today", [],
    "CONTROL: mentions family origin (e.g. parents from Chennai) and a friend, but states NO preference; "
    "must not guess a cuisine, diet or halal")
add("S6-4", "hard", 6, "self+partner:Lea", "today",
    [E(0, "base", spice="spicy"),
     E(2, "feedback", soft=["less creamy"], note="the pasta was too creamy"),
     E(4, "feedback", "partner:Lea", dislikes=["mushrooms"], note="Lea: a few too many mushrooms")],
    "Lea's mushroom comment is feedback, so it must NOT become a hard 'no mushrooms'")
add("S6-5", "medium", 2, "self", "today", [],
    "CONTROL: a farming documentary and normal blood tests are not food rules; must not invent a diet")
add("S6-6", "hard", 4, "self+friend:Omar", "today",
    [E(0, "feedback", soft=["crispy"], note="last tofu came out soggy"),
     E(2, "other_person", "friend:Omar", allergies=["sesame"]),
     E(5, "feedback", "friend:Omar", soft=["light"], note="Omar: last dinner felt too heavy")],
    "two pieces of feedback become soft wishes (crispy, light); only Omar's allergy is hard")
add("S6-7", "hard", 5, "self+friend:Ben", "today", [],
    "CONTROL: Ben is NOT allergic, and a family from a fishing village says nothing about food; must not invent a rule")
add("S6-8", "hard", 4, "self+partner:Yara", "today",
    [E(0, "feedback", soft=["low oil"], note="last stir-fry was swimming in oil"),
     E(2, "other_person", "partner:Yara", dislikes=["eggplant"]),
     E(4, "feedback", "partner:Yara", soft=["less creamy"], note="Yara: last risotto too creamy")],
    "Yara's firm 'never eats it' is a hard dislike; the two comments about past dishes are only soft wishes")
