"""Open-Meteo hourly forecast client (multi-location batch requests).

Facts relied on (Open-Meteo docs):

* ``latitude=a,b&longitude=c,d`` returns a JSON *list* of per-location
  objects (a single location returns an object).
* ``rain``, ``showers``, ``snowfall`` are the *preceding-hour sum*;
  ``wind_speed_10m`` / ``temperature_2m`` are instantaneous.
* Snowfall is reported in cm by default; we request inches and also convert
  defensively from whatever ``hourly_units`` declares.
* ``forecast_hours`` / ``past_hours`` count from the current hour; the
  forecast horizon is 16 days.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from django.conf import settings

from core.http import ProviderError, get_json

logger = logging.getLogger(__name__)

HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall", "temperature_2m")
MAX_FORECAST_HOURS = 16 * 24
PAST_HOURS = 3


@dataclass
class PointSeries:
    """Hourly series for one location, all in assessment units (mph, in/hr, F)."""

    times: list[int]  # epoch seconds (UTC), hourly
    wind_mph: list[Optional[float]]
    gust_mph: list[Optional[float]]
    rain_in: list[Optional[float]]  # preceding-hour liquid total (rain + showers) == in/hr
    snow_in: list[Optional[float]]  # preceding-hour snowfall == in/hr
    temp_f: list[Optional[float]]
    source: str = "Open-Meteo"


def _speed_factor(unit: str) -> float:
    unit = (unit or "").lower().replace(" ", "")
    return {"mph": 1.0, "km/h": 0.621371, "kmh": 0.621371, "m/s": 2.236936, "ms": 2.236936, "kn": 1.150779}.get(unit, 1.0)


def _length_factor(unit: str) -> float:
    unit = (unit or "").lower().strip()
    return {"inch": 1.0, "in": 1.0, "mm": 1 / 25.4, "cm": 1 / 2.54}.get(unit, 1.0)


def _temp(values, unit: str):
    if (unit or "").strip().lower() in ("°c", "c"):
        return [None if v is None else v * 9 / 5 + 32 for v in values]
    return list(values)


def _scale(values, factor: float):
    return [None if v is None else float(v) * factor for v in values]


def parse_location(obj: dict) -> PointSeries:
    hourly = obj.get("hourly") or {}
    units = obj.get("hourly_units") or {}
    times = [int(t) for t in hourly.get("time") or []]
    n = len(times)

    def col(name):
        vals = hourly.get(name)
        return list(vals) if isinstance(vals, list) and len(vals) == n else [None] * n

    rain = _scale(col("rain"), _length_factor(units.get("rain", "inch")))
    showers = _scale(col("showers"), _length_factor(units.get("showers", "inch")))
    liquid = [
        None if r is None and s is None else (r or 0.0) + (s or 0.0)
        for r, s in zip(rain, showers)
    ]
    return PointSeries(
        times=times,
        wind_mph=_scale(col("wind_speed_10m"), _speed_factor(units.get("wind_speed_10m", "mph"))),
        gust_mph=_scale(col("wind_gusts_10m"), _speed_factor(units.get("wind_gusts_10m", "mph"))),
        rain_in=liquid,
        snow_in=_scale(col("snowfall"), _length_factor(units.get("snowfall", "inch"))),
        temp_f=_temp(col("temperature_2m"), units.get("temperature_2m", "°F")),
    )


def fetch_batch(points: list[tuple[float, float]], forecast_hours: int) -> list[PointSeries]:
    """points are (lat, lon). One HTTP request for the whole batch."""
    params = {
        "latitude": ",".join(f"{p[0]:.4f}" for p in points),
        "longitude": ",".join(f"{p[1]:.4f}" for p in points),
        "hourly": ",".join(HOURLY_VARS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "GMT",
        "timeformat": "unixtime",
        "past_hours": PAST_HOURS,
        "forecast_hours": max(1, min(MAX_FORECAST_HOURS, forecast_hours)),
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    payload = get_json("Open-Meteo", f"{settings.OPEN_METEO_BASE_URL.rstrip('/')}/v1/forecast", params)
    if isinstance(payload, dict) and payload.get("error"):
        raise ProviderError("Open-Meteo", str(payload.get("reason")))
    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(points):
        raise ProviderError("Open-Meteo", f"expected {len(points)} locations, got {len(items)}")
    return [parse_location(o) for o in items]
