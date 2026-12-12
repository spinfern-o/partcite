import re

# unit -> (factor to base, base)
_UNITS = {
    "in": (25.4, "mm"), '"': (25.4, "mm"), "inch": (25.4, "mm"), "inches": (25.4, "mm"),
    "\u201d": (25.4, "mm"), "\u2033": (25.4, "mm"), "mm": (1, "mm"), "cm": (10, "mm"),
    "lb": (0.45359237, "kg"), "lbs": (0.45359237, "kg"), "kg": (1, "kg"), "kgs": (1, "kg"),
}


def normalize_sku(s: str) -> str:
    return re.sub(r"[\s\-\u2010-\u2015\u2212]", "", s).upper()


def to_base_unit(value: float, unit: str) -> tuple[float, str]:
    try:
        factor, base = _UNITS[unit.strip().lower().rstrip(".")]
    except KeyError:
        raise ValueError(f"unknown unit: {unit!r}") from None
    return round(value * factor, 6), base
