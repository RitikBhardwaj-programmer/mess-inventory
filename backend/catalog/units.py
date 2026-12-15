"""Unit text normalisation for duplicate detection."""

import re

UNIT_ALIASES = {
    "kg": "kg",
    "kgs": "kg",
    "kilo": "kg",
    "kilogram": "kg",
    "g": "g",
    "gm": "g",
    "gram": "g",
    "l": "l",
    "ltr": "l",
    "litre": "l",
    "liter": "l",
    "ml": "ml",
    "millilitre": "ml",
    "milliliter": "ml",
    "pcs": "pcs",
    "pc": "pcs",
    "piece": "pcs",
    "nos": "pcs",
    "dozen": "dozen",
    "doz": "dozen",
    "packet": "packet",
    "pkt": "packet",
}


def normalise_unit(text):
    """Normalise a unit code or name to catch case, dot, space, plural and alias duplicates."""
    cleaned = re.sub(r"[\s.]+", "", (text or "").lower())
    if not cleaned:
        return ""
    if cleaned in UNIT_ALIASES:
        return UNIT_ALIASES[cleaned]
    if cleaned.endswith(("ses", "xes", "zes", "ches", "shes")):
        cleaned = cleaned[:-2]
    elif cleaned.endswith("s") and not cleaned.endswith("ss"):
        cleaned = cleaned[:-1]
    return UNIT_ALIASES.get(cleaned, cleaned)
