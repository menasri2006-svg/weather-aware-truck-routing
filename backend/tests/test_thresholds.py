"""Every boundary of the assessment's wind / rain / snow table."""
import pytest

from risk_engine.levels import Risk
from risk_engine.thresholds import classify_rain, classify_snow, classify_wind

L, M, H, S, N = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


@pytest.mark.parametrize(
    "mph,expected",
    [
        (0, L), (24.9, L), (24.94, L),  # <25 Low (24.94 normalises to 24.9)
        (25, M), (25.0, M), (30, M), (34, M), (34.9, M),  # 25-34 Moderate, fractional gap -> lower band
        (35, H), (44, H), (44.9, H),  # 35-44 High
        (45, S), (54, S), (54.9, S),  # 45-54 Severe
        (55, N), (55.0, N), (80, N),  # >=55 No Travel
    ],
)
def test_wind_boundaries(mph, expected):
    assert classify_wind(mph) == expected


@pytest.mark.parametrize(
    "rate,expected",
    [
        (0, L), (0.099, L),  # <0.10 Low
        (0.10, M), (0.2, M), (0.249, M),  # 0.10 is Moderate (Low is strictly <0.10)
        (0.25, H), (0.4, H), (0.499, H),  # shared boundary 0.25 -> more severe band (High)
        (0.50, S), (0.75, S), (1.00, S),  # shared boundary 0.50 -> Severe; 1.00 is Severe (No Travel is >1.00)
        (1.001, N), (1.5, N),  # >1.00 No Travel
    ],
)
def test_rain_boundaries(rate, expected):
    assert classify_rain(rate) == expected


@pytest.mark.parametrize(
    "rate,expected",
    [
        (0, L), (0.499, L),  # <0.5 Low
        (0.5, M), (0.999, M),  # 0.5 Moderate
        (1.0, H), (1.999, H),  # shared boundary 1.0 -> High
        (2.0, S), (2.5, S), (3.0, S),  # shared boundary 2.0 -> Severe; 3.0 Severe (No Travel is >3.0)
        (3.001, N), (4, N),  # >3.0 No Travel
    ],
)
def test_snow_boundaries(rate, expected):
    assert classify_snow(rate) == expected


def test_unit_conversion_float_noise_does_not_flip_band():
    # 2.54 mm/hr converted to inches is 0.09999999999999999 in floating point.
    assert classify_rain(2.54 / 25.4) == M
    assert classify_wind(54.99999999) == N  # 0.1 mph provider precision -> 55.0


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), -1, "abc"])
def test_missing_or_invalid_values_are_unknown_not_low(bad):
    assert classify_wind(bad) is None
    assert classify_rain(bad) is None
    assert classify_snow(bad) is None
