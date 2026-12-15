"""Combined checkpoint risk: most severe condition wins, missing data is unknown."""
from risk_engine.assess import WeatherSample, assess
from risk_engine.levels import Risk


def test_combined_risk_is_most_severe_component_not_average():
    a = assess(WeatherSample(wind_mph=10, rain_in_hr=0.0, snow_in_hr=2.2), 20_000)
    assert a.wind_risk == Risk.LOW and a.rain_risk == Risk.LOW and a.snow_risk == Risk.SEVERE
    assert a.effective_risk == Risk.SEVERE
    assert any("Snow" in d for d in a.drivers)


def test_all_components_low():
    assert assess(WeatherSample(5, 0, 0), 20_000).effective_risk == Risk.LOW


def test_missing_component_makes_checkpoint_unknown():
    a = assess(WeatherSample(wind_mph=10, rain_in_hr=None, snow_in_hr=0.0), 20_000)
    assert a.complete is False
    assert a.effective_risk is None
    d = a.to_dict()
    assert d["adjusted_risk"] == "unknown"
    assert d["weather_risk_lower_bound"] == "low"


def test_missing_component_but_known_no_travel_is_still_no_travel():
    a = assess(WeatherSample(wind_mph=60, rain_in_hr=None, snow_in_hr=None), 20_000)
    assert a.complete is False
    assert a.effective_risk == Risk.NO_TRAVEL


def test_all_missing_is_unknown():
    a = assess(WeatherSample(None, None, None), 20_000)
    assert a.effective_risk is None
    assert a.weather_risk is None
