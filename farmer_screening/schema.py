"""Canonical per-farmer record schema shared by the loader, generator and engine."""

from __future__ import annotations

METHODOLOGY_VERSION = "farmer-screening-v2-alpha"
DISCLAIMER = (
    "Screening signal only. It prioritises a farmer's milk for a re-test or a lab sample; "
    "it does not identify an adulterant, establish intent, or prove fraud, and must never be "
    "the sole basis for rejecting milk or penalising a farmer."
)

# One row per society x farmer x date x shift.
REQUIRED_COLUMNS = ["society_id", "farmer_id", "date", "shift", "quantity_l", "fat_pct", "snf_pct"]
OPTIONAL_COLUMNS = ["clr", "milk_type", "analyser_id"]
CANONICAL_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS
KEY_COLUMNS = ["society_id", "farmer_id", "date", "shift"]

SHIFTS = ("M", "E")
MILK_TYPES = ("cow", "buffalo", "mixed")

# Plausibility ranges for row-level rejection. They reject unit/format errors
# (e.g. fat 45 instead of 4.5), not "unusual" milk.
VALUE_RANGES = {
    "quantity_l": (0.0, 500.0),  # exclusive lower bound
    "fat_pct": (0.1, 15.0),
    "snf_pct": (4.0, 14.0),
    "clr": (10.0, 45.0),
}

# Many AMCUs report SNF computed from fat and CLR (Indian practice, approx.):
# SNF = CLR/4 + 0.25*fat + 0.44. It is a derived value, so SNF and CLR are not
# independent confirmations of each other.
SNF_FROM_CLR_FAT = (0.25, 0.25, 0.44)  # (clr coef, fat coef, intercept)


def snf_from(clr, fat):
    a, b, c = SNF_FROM_CLR_FAT
    return a * clr + b * fat + c


def clr_from(snf, fat):
    a, b, c = SNF_FROM_CLR_FAT
    return (snf - b * fat - c) / a
