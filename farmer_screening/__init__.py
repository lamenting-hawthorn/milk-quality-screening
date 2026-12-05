"""Farmer-level milk quality screening on routine AMCU records.

Screening signals only: nothing in this package proves adulteration or fraud,
and no output ever recommends rejecting a farmer's milk automatically.
"""

from farmer_screening.schema import DISCLAIMER, METHODOLOGY_VERSION

__all__ = ["DISCLAIMER", "METHODOLOGY_VERSION"]
__version__ = "0.1.0"
