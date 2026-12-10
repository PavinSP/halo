"""Constants for the data engine: sizes, name banks, cuisines, persona profiles."""
from __future__ import annotations

FAMILIES = ["S1_ownership", "S2_temporal", "S3_update", "S4_hidden", "S5_conflict", "S6_implicit_control"]
SHORT = {f.split("_")[0]: f for f in FAMILIES}                      # "S1" -> "S1_ownership"

# Target training sizes per family (validation uses the same mix, 300 rows, different seeds)
TRAIN_SIZES = {"S1": 500, "S2": 500, "S3": 500, "S4": 500, "S5": 400, "S6": 600}   # = 3,000
VAL_TOTAL = 300
CONTROL_EVERY = 4                                                    # S6: every 4th row is a no-personalisation control (>= 150 of 600)

NAMES_F = ["Lea", "Priya", "Mei", "Sofia", "Fatima", "Anika", "Elif", "Ines", "Hana", "Marta", "Clara", "Nina", "Aisha"]
NAMES_M = ["Arjun", "Jonas", "Omar", "Lukas", "Chen", "Tom", "Ravi", "Noah", "Kofi", "Dev", "Yusuf", "Felix", "Ben"]
NAMES = NAMES_F + NAMES_M
# relation -> which name pool fits (None = any). Prevents "my brother Sofia".
RELATIONS = {"friend": None, "partner": None, "flatmate": None, "guest": None, "colleague": None,
             "mother": "F", "sister": "F", "brother": "M"}
CUISINES = ["South Indian", "North Indian", "Italian", "Thai", "Mexican", "Lebanese", "Japanese", "German", "Greek",
            "Chinese", "Korean", "Ethiopian", "Turkish", "French", "Vietnamese", "Spanish"]
LIKES_POOL = ["tofu", "lentils", "mushrooms", "chicken", "paneer", "salmon", "eggs", "chickpeas", "cheese", "peanuts",
              "pasta", "rice", "avocado", "beef", "halloumi", "tempeh"]
DISLIKES_POOL = ["mushrooms", "olives", "coriander", "eggplant", "raw onion", "bell peppers", "cabbage", "beetroot", "okra",
                 "cauliflower"]   # ingredients only: a dislike is the hard rule "no <ingredient>" in the contract

# (profile used ONLY as writing style for the teacher, city, country code, code-switch language, cuisine of origin)
# Diet and allergies are sampled independently of this on purpose: never derive constraints from nationality.
PROFILES = [
    ("Indian master's student in Würzburg", "Würzburg", "DE", "Tamil", "South Indian"),
    ("German software developer in Munich", "Munich", "DE", None, "German"),
    ("Turkish-German nurse in Cologne", "Cologne", "DE", "Turkish", "Turkish"),
    ("Italian PhD student in Berlin", "Berlin", "DE", "Italian", "Italian"),
    ("Brazilian exchange student in Hamburg", "Hamburg", "DE", "Portuguese", "Brazilian"),
    ("retired teacher in Leipzig", "Leipzig", "DE", None, "German"),
    ("Chinese master's student in Stuttgart", "Stuttgart", "DE", "Mandarin", "Chinese"),
    ("software engineer in Bangalore", "Bangalore", "IN", "Kannada", "South Indian"),
    ("marketing manager in Delhi", "Delhi", "IN", "Hindi", "North Indian"),
    ("student in London", "London", "GB", None, "British"),
    ("father of two in Paris", "Paris", "FR", "French", "French"),
    ("barista in Austin", "Austin", "US", None, "American"),
    ("freelance designer in Amsterdam", "Amsterdam", "NL", "Dutch", "Dutch"),
    ("Nigerian postdoc in Hamburg", "Hamburg", "DE", "Yoruba", "Nigerian"),
]
TONES = ["casual, lowercase, a few emojis", "polite and fairly formal", "short and blunt", "chatty, occasional typos",
         "enthusiastic, lots of exclamation marks", "tired student with dry humour", "busy parent writing in a hurry",
         "careful, writes full sentences"]
