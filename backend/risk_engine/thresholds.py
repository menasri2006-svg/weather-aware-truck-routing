"""Exact weather thresholds from the assessment brief.

Assessment table (unchanged):

    Condition  Low          Moderate    High        Severe      No Travel
    Wind       <25 mph      25-34       35-44       45-54       >=55 mph
    Rain       <0.10 in/hr  0.10-0.25   0.25-0.50   0.50-1.00   >1.00
    Snow       <0.5 in/hr   0.5-1.0     1.0-2.0     2.0-3.0     >3.0

Boundary interpretation (documented in README, covered by tests):

* Every explicit ``<``, ``>=`` and ``>`` in the table is implemented literally.
  Wind 55.0 is No Travel; rain 1.00 is Severe (No Travel is ``> 1.00``);
  snow 3.0 is Severe (No Travel is ``> 3.0``); rain 0.10 is Moderate (Low is
  ``< 0.10``); snow 0.5 is Moderate (Low is ``< 0.5``).
* Wind bands are written in whole mph (25-34, 35-44, 45-54). Provider data is
  fractional, so bands are applied as half-open intervals [25,35), [35,45),
  [45,55): 34.9 mph is Moderate, 35.0 mph is High. No threshold value moves.
* Rain and snow bands share their interior endpoints (0.25, 0.50 / 1.0, 2.0
  appear in two bands). A value exactly on a shared endpoint is assigned the
  MORE SEVERE band (safety-conservative): rain 0.25 -> High, 0.50 -> Severe;
  snow 1.0 -> High, 2.0 -> Severe.
* Inputs are normalised to the provider's reporting precision before
  comparison (0.1 mph, 0.001 in/hr) so unit-conversion float noise
  (e.g. 2.54 mm -> 0.09999999 in) cannot flip a band.
"""
from __future__ import annotations

import math
from typing import Optional

from .levels import Risk

# Wind (mph) - lower bound of each band, inclusive.
WIND_MODERATE = 25.0
WIND_HIGH = 35.0
WIND_SEVERE = 45.0
WIND_NO_TRAVEL = 55.0

# Rain (in/hr)
RAIN_MODERATE = 0.10
RAIN_HIGH = 0.25
RAIN_SEVERE = 0.50
RAIN_NO_TRAVEL_ABOVE = 1.00  # strictly greater than

# Snow (in/hr)
SNOW_MODERATE = 0.5
SNOW_HIGH = 1.0
SNOW_SEVERE = 2.0
SNOW_NO_TRAVEL_ABOVE = 3.0  # strictly greater than

WIND_PRECISION = 1  # decimals (0.1 mph)
PRECIP_PRECISION = 3  # decimals (0.001 in/hr)


def _clean(value: Optional[float], precision: int) -> Optional[float]:
    """Return a finite, non-negative value rounded to precision, else None."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v) or v < 0:
        return None
    return round(v, precision)


def normalize_wind(mph: Optional[float]) -> Optional[float]:
    return _clean(mph, WIND_PRECISION)


def normalize_precip(in_per_hr: Optional[float]) -> Optional[float]:
    return _clean(in_per_hr, PRECIP_PRECISION)


def classify_wind(mph: Optional[float]) -> Optional[Risk]:
    v = normalize_wind(mph)
    if v is None:
        return None
    if v >= WIND_NO_TRAVEL:
        return Risk.NO_TRAVEL
    if v >= WIND_SEVERE:
        return Risk.SEVERE
    if v >= WIND_HIGH:
        return Risk.HIGH
    if v >= WIND_MODERATE:
        return Risk.MODERATE
    return Risk.LOW


def classify_rain(in_per_hr: Optional[float]) -> Optional[Risk]:
    v = normalize_precip(in_per_hr)
    if v is None:
        return None
    if v > RAIN_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    if v >= RAIN_SEVERE:
        return Risk.SEVERE
    if v >= RAIN_HIGH:
        return Risk.HIGH
    if v >= RAIN_MODERATE:
        return Risk.MODERATE
    return Risk.LOW


def classify_snow(in_per_hr: Optional[float]) -> Optional[Risk]:
    v = normalize_precip(in_per_hr)
    if v is None:
        return None
    if v > SNOW_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    if v >= SNOW_SEVERE:
        return Risk.SEVERE
    if v >= SNOW_HIGH:
        return Risk.HIGH
    if v >= SNOW_MODERATE:
        return Risk.MODERATE
    return Risk.LOW
