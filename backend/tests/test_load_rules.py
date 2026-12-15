"""Load-based wind adjustments, including the strict > 30,000 / > 40,000 lb boundaries."""
import pytest

from risk_engine.assess import WeatherSample, assess
from risk_engine.levels import Risk
from risk_engine.load_rules import load_rule_for


def calm(wind):
    return WeatherSample(wind_mph=wind, rain_in_hr=0.0, snow_in_hr=0.0)


@pytest.mark.parametrize("load", [0, 10_000, 30_000, 45_000, 80_000])
def test_wind_55_is_no_travel_for_every_load(load):
    a = assess(calm(55), load)
    assert a.weather_risk == Risk.NO_TRAVEL
    assert a.effective_risk == Risk.NO_TRAVEL


@pytest.mark.parametrize(
    "wind,load,expected",
    [
        (45, 30_000, Risk.SEVERE),  # exactly 30,000 does NOT satisfy > 30,000
        (45, 30_000.5, Risk.NO_TRAVEL),
        (45, 30_001, Risk.NO_TRAVEL),
        (54.9, 30_001, Risk.NO_TRAVEL),
        (54.9, 29_999, Risk.SEVERE),
        (44.9, 50_000, Risk.SEVERE),  # 44.9 is in the 35-44 band -> rule 3, not rule 2
    ],
)
def test_rule_2_wind_45_54_over_30k(wind, load, expected):
    assert assess(calm(wind), load).effective_risk == expected


@pytest.mark.parametrize(
    "wind,load,expected",
    [
        (35, 40_000, Risk.HIGH),  # exactly 40,000 does NOT satisfy > 40,000
        (35, 40_001, Risk.SEVERE),
        (44.9, 40_001, Risk.SEVERE),
        (44.9, 39_999, Risk.HIGH),
        (34.9, 60_000, Risk.MODERATE),  # below 35 mph: no load rule applies
    ],
)
def test_rule_3_wind_35_44_over_40k(wind, load, expected):
    assert assess(calm(wind), load).effective_risk == expected


def test_weather_and_adjusted_risk_are_preserved_separately():
    a = assess(calm(47), 42_000)
    d = a.to_dict()
    assert d["weather_risk"] == "severe"
    assert d["adjusted_risk"] == "no_travel"
    assert d["load_adjusted"] is True
    assert d["load_rule"] == "wind_45_54_load_over_30k"


def test_load_rule_never_downgrades_existing_weather_risk():
    # Wind 36 mph + 41,000 lb -> rule says Severe, but heavy rain is already No Travel.
    a = assess(WeatherSample(36, 1.2, 0), 41_000)
    assert a.weather_risk == Risk.NO_TRAVEL
    assert a.effective_risk == Risk.NO_TRAVEL
    assert a.load_adjusted is False
    # Snow already Severe; rule 3 (Severe) leaves it Severe, not lower.
    b = assess(WeatherSample(36, 0, 2.5), 41_000)
    assert b.effective_risk == Risk.SEVERE


def test_rule_needs_wind_data():
    assert load_rule_for(None, 80_000) is None
