"""TEMPORARY seasonal-produce stub (owner of the real table: knowledge owner, tastealign/knowledge/seasonal.csv)."""
from __future__ import annotations

_TEMPERATE = {
    "winter": ["cabbage", "kale", "leeks", "carrots", "beetroot", "celeriac", "parsnips", "potatoes", "apples"],
    "spring": ["asparagus", "spinach", "radishes", "peas", "rhubarb", "wild garlic", "spring onions"],
    "summer": ["tomatoes", "zucchini", "cucumber", "bell peppers", "green beans", "corn", "berries", "eggplant"],
    "autumn": ["pumpkin", "mushrooms", "cauliflower", "brussels sprouts", "pears", "plums", "squash", "beans"],
}
_INDIA = {
    "summer": ["mango", "okra", "bottle gourd", "cucumber", "raw banana", "drumstick"],
    "monsoon": ["corn", "pumpkin", "ridge gourd", "colocasia", "green beans", "bitter gourd"],
    "winter": ["cauliflower", "peas", "carrots", "spinach", "radish", "fenugreek leaves", "turnip"],
}

def _temperate_season(m: int) -> str:
    return "winter" if m in (12, 1, 2) else "spring" if m in (3, 4, 5) else "summer" if m in (6, 7, 8) else "autumn"

def _india_season(m: int) -> str:
    return "summer" if m in (3, 4, 5, 6) else "monsoon" if m in (7, 8, 9) else "winter"

def produce(country: str, month: int) -> list[str]:
    """Vegetables/fruit in season for a country code and month (1-12)."""
    if country == "IN":
        return _INDIA[_india_season(month)]
    return _TEMPERATE[_temperate_season(month)]
