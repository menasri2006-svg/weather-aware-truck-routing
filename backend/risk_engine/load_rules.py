"""Load-based wind adjustments from the assessment brief.

    1. Wind >= 55 mph                      -> No Travel for any load
    2. Wind 45-54 mph AND load > 30,000 lb -> No Travel
    3. Wind 35-44 mph AND load > 40,000 lb -> Severe

* Load comparisons are strict: exactly 30,000 lb / 40,000 lb do NOT trigger.
* Wind bands use the same half-open intervals as the weather table
  ([45, 55) and [35, 45)).
* Adjustments are applied after the weather risk and can only raise it:
  ``adjusted = max(weather_risk, rule_level)``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .levels import Risk
from .thresholds import WIND_HIGH, WIND_NO_TRAVEL, WIND_SEVERE, normalize_wind

LOAD_NO_TRAVEL_ABOVE_LB = 30_000
LOAD_SEVERE_ABOVE_LB = 40_000


@dataclass(frozen=True)
class LoadRule:
    rule_id: str
    level: Risk
    description: str


def load_rule_for(wind_mph: Optional[float], load_lb: float) -> Optional[LoadRule]:
    wind = normalize_wind(wind_mph)
    if wind is None:
        return None
    if wind >= WIND_NO_TRAVEL:
        return LoadRule(
            "wind_55_any_load",
            Risk.NO_TRAVEL,
            f"Wind {wind:.0f} mph is >= 55 mph: No Travel for any load.",
        )
    if WIND_SEVERE <= wind < WIND_NO_TRAVEL and load_lb > LOAD_NO_TRAVEL_ABOVE_LB:
        return LoadRule(
            "wind_45_54_load_over_30k",
            Risk.NO_TRAVEL,
            f"Wind {wind:.0f} mph (45-54) with load {load_lb:,.0f} lb > 30,000 lb: No Travel.",
        )
    if WIND_HIGH <= wind < WIND_SEVERE and load_lb > LOAD_SEVERE_ABOVE_LB:
        return LoadRule(
            "wind_35_44_load_over_40k",
            Risk.SEVERE,
            f"Wind {wind:.0f} mph (35-44) with load {load_lb:,.0f} lb > 40,000 lb: Severe.",
        )
    return None
