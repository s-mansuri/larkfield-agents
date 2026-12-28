"""Conversions between AED and fils."""


def to_fils(aed: float) -> int:
    return int(round(aed * 100))


def to_aed(fils: int) -> float:
    return fils / 100
