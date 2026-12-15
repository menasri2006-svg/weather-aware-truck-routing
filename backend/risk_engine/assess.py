"""Checkpoint-level risk assessment (weather risk + load adjustment).

Aggregation: the checkpoint's weather risk is the MOST SEVERE of the wind,
rain and snow classifications (never an average).

Missing data: if any of wind / rain / snow is missing the assessment is
*incomplete*. The most severe known component is kept as a lower bound, but
the checkpoint's effective risk is ``None`` (unknown) - unless the lower bound
is already No Travel, in which case the missing variable cannot change the
outcome and the checkpoint is definitively No Travel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .levels import Risk, max_risk, risk_key
from .load_rules import load_rule_for
from .thresholds import (
    classify_rain,
    classify_snow,
    classify_wind,
    normalize_precip,
    normalize_wind,
)


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]


@dataclass
class RiskAssessment:
    wind_risk: Optional[Risk]
    rain_risk: Optional[Risk]
    snow_risk: Optional[Risk]
    weather_risk: Optional[Risk]  # most severe known component (lower bound if incomplete)
    adjusted_risk: Optional[Risk]  # after load rules (lower bound if incomplete)
    complete: bool
    load_rule_id: Optional[str] = None
    load_rule_description: Optional[str] = None
    drivers: list[str] = field(default_factory=list)

    @property
    def effective_risk(self) -> Optional[Risk]:
        """Risk used for route analysis; None means unknown."""
        if self.complete:
            return self.adjusted_risk
        if self.adjusted_risk == Risk.NO_TRAVEL:
            return Risk.NO_TRAVEL
        return None

    @property
    def effective_weather_risk(self) -> Optional[Risk]:
        """Weather-only risk before load rules; None means unknown."""
        if self.complete:
            return self.weather_risk
        if self.weather_risk == Risk.NO_TRAVEL:
            return Risk.NO_TRAVEL
        return None

    @property
    def load_adjusted(self) -> bool:
        return (
            self.adjusted_risk is not None
            and self.weather_risk is not None
            and self.adjusted_risk > self.weather_risk
        )

    def to_dict(self) -> dict:
        return {
            "wind_risk": risk_key(self.wind_risk),
            "rain_risk": risk_key(self.rain_risk),
            "snow_risk": risk_key(self.snow_risk),
            "weather_risk": risk_key(self.effective_weather_risk),
            "weather_risk_lower_bound": None if self.complete else risk_key(self.weather_risk),
            "adjusted_risk": risk_key(self.effective_risk),
            "risk_score": None if self.effective_risk is None else int(self.effective_risk),
            "complete": self.complete,
            "load_adjusted": self.load_adjusted,
            "load_rule": self.load_rule_id,
            "load_rule_description": self.load_rule_description,
            "drivers": self.drivers,
        }


def assess(sample: WeatherSample, load_lb: float) -> RiskAssessment:
    wind = normalize_wind(sample.wind_mph)
    rain = normalize_precip(sample.rain_in_hr)
    snow = normalize_precip(sample.snow_in_hr)

    wind_r = classify_wind(wind)
    rain_r = classify_rain(rain)
    snow_r = classify_snow(snow)
    complete = wind_r is not None and rain_r is not None and snow_r is not None

    weather = max_risk([wind_r, rain_r, snow_r])
    adjusted = weather
    rule = load_rule_for(wind, load_lb)
    if rule is not None:
        adjusted = rule.level if adjusted is None else max(adjusted, rule.level)

    drivers: list[str] = []
    if weather is not None:
        if wind_r == weather:
            drivers.append(f"Wind {wind:.0f} mph ({wind_r.label})")
        if rain_r == weather:
            drivers.append(f"Rain {rain:.2f} in/hr ({rain_r.label})")
        if snow_r == weather:
            drivers.append(f"Snow {snow:.2f} in/hr ({snow_r.label})")
    if rule is not None and adjusted is not None and (weather is None or adjusted > weather):
        drivers.append(f"Load rule: {rule.description}")
    missing = [n for n, r in (("wind", wind_r), ("rain", rain_r), ("snow", snow_r)) if r is None]
    if missing:
        drivers.append("Missing forecast: " + ", ".join(missing))

    return RiskAssessment(
        wind_risk=wind_r,
        rain_risk=rain_r,
        snow_risk=snow_r,
        weather_risk=weather,
        adjusted_risk=adjusted,
        complete=complete,
        load_rule_id=rule.rule_id if rule else None,
        load_rule_description=rule.description if rule else None,
        drivers=drivers,
    )
