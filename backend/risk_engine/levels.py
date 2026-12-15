"""Risk levels shared by the whole backend.

Levels are ordered integers so "most severe wins" is simply ``max()``.
``None`` is used everywhere to mean *unknown* (missing forecast data); it is
never coerced to ``Risk.LOW``.
"""
from __future__ import annotations

from enum import IntEnum
from typing import Iterable, Optional


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def key(self) -> str:
        return _KEYS[self]

    @property
    def label(self) -> str:
        return _LABELS[self]


_KEYS = {
    Risk.LOW: "low",
    Risk.MODERATE: "moderate",
    Risk.HIGH: "high",
    Risk.SEVERE: "severe",
    Risk.NO_TRAVEL: "no_travel",
}
_LABELS = {
    Risk.LOW: "Low",
    Risk.MODERATE: "Moderate",
    Risk.HIGH: "High",
    Risk.SEVERE: "Severe",
    Risk.NO_TRAVEL: "No Travel",
}

ALL_LEVELS: tuple[Risk, ...] = tuple(Risk)
UNKNOWN_KEY = "unknown"


def risk_key(level: Optional[Risk]) -> str:
    return UNKNOWN_KEY if level is None else level.key


def max_risk(levels: Iterable[Optional[Risk]]) -> Optional[Risk]:
    """Most severe of the *known* levels, or None if none are known."""
    known = [lvl for lvl in levels if lvl is not None]
    return max(known) if known else None
