"""Forecast retrieval, caching and time interpolation.

* Locations are snapped to a 0.02 deg (~2 km) grid. That is finer than the
  forecast models behind Open-Meteo in North America (HRRR 3 km, GFS ~13 km),
  so it loses no information but lets overlapping routes share requests.
* Each snapped location's hourly series is cached (default 30 min) and
  re-used for any departure time it covers - moving the forecast slider or
  re-analysing the same corridor makes no new upstream calls.
* Uncached locations are fetched in batches of 100 per HTTP request, with up
  to 4 requests in parallel. A failed batch marks only its own locations as
  unavailable.

Time interpolation at an arrival time ``t``:

* Wind / gusts / temperature (instantaneous values): linear interpolation
  between the forecast hours either side of ``t``.
* Rain / snow (preceding-hour totals, i.e. average in/hr over the hour): the
  value of the hourly bucket that contains ``t`` - the bucket labelled
  ``ceil(t)`` covering (ceil(t)-1h, ceil(t)].
* If ``t`` is outside the returned series the value is ``None`` with a reason
  (``beyond_forecast_horizon`` etc.). Current weather is never substituted.
"""
from __future__ import annotations

import bisect
import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from django.conf import settings
from django.core.cache import cache

from core.http import ProviderError

from .open_meteo import MAX_FORECAST_HOURS, PointSeries

logger = logging.getLogger(__name__)

GRID_DEG = 0.02
BATCH_SIZE = 100
MAX_PARALLEL = 4
HOUR = 3600

# Availability reasons
OK = "ok"
BEYOND_HORIZON = "beyond_forecast_horizon"
BEFORE_COVERAGE = "before_forecast_coverage"
PROVIDER_ERROR = "provider_error"
NOT_REQUESTED = "skipped_quota_guard"
MISSING_VALUE = "missing_value"


def snap(lat: float, lon: float) -> tuple[float, float]:
    return (round(round(lat / GRID_DEG) * GRID_DEG, 4), round(round(lon / GRID_DEG) * GRID_DEG, 4))


@dataclass
class Sample:
    wind_mph: Optional[float]
    gust_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]
    temp_f: Optional[float]
    status: str
    valid_time: int  # epoch the values describe (the arrival time)
    wind_hours: Optional[tuple[int, int]] = None
    precip_hour_ending: Optional[int] = None

    @property
    def available(self) -> bool:
        return self.status == OK


def _interp(times, values, t) -> tuple[Optional[float], Optional[tuple[int, int]]]:
    i = bisect.bisect_right(times, t) - 1
    if i < 0:
        return None, None
    if times[i] == t:
        return values[i], (times[i], times[i])
    if i + 1 >= len(times):
        return None, None
    a, b = values[i], values[i + 1]
    if a is None or b is None:
        return None, None
    f = (t - times[i]) / (times[i + 1] - times[i])
    return a + (b - a) * f, (times[i], times[i + 1])


def sample_series(series: Optional[PointSeries], t: int, failure: str = PROVIDER_ERROR) -> Sample:
    if series is None or not series.times:
        return Sample(None, None, None, None, None, failure, t)
    times = series.times
    if t > times[-1]:
        return Sample(None, None, None, None, None, BEYOND_HORIZON, t)
    if t < times[0]:
        return Sample(None, None, None, None, None, BEFORE_COVERAGE, t)

    wind, wind_hours = _interp(times, series.wind_mph, t)
    gust, _ = _interp(times, series.gust_mph, t)
    temp, _ = _interp(times, series.temp_f, t)
    label = int(math.ceil(t / HOUR) * HOUR)
    j = bisect.bisect_left(times, label)
    if j < len(times) and times[j] == label:
        rain, snow = series.rain_in[j], series.snow_in[j]
    else:
        rain = snow = None
    status = OK if None not in (wind, rain, snow) else (
        BEYOND_HORIZON if label > times[-1] or (wind is None and t + HOUR > times[-1]) else MISSING_VALUE
    )
    return Sample(
        wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow, temp_f=temp,
        status=status, valid_time=t, wind_hours=wind_hours,
        precip_hour_ending=label if rain is not None else None,
    )


@dataclass
class WeatherBook:
    series: dict[tuple[float, float], Optional[PointSeries]] = field(default_factory=dict)
    failures: dict[tuple[float, float], str] = field(default_factory=dict)
    provider: str = "Open-Meteo"
    requested_locations: int = 0
    fetched_locations: int = 0
    cached_locations: int = 0
    horizon_end: Optional[int] = None

    def sample(self, lat: float, lon: float, t: int) -> Sample:
        key = snap(lat, lon)
        return sample_series(self.series.get(key), t, self.failures.get(key, PROVIDER_ERROR))


def _get_fetcher():
    if settings.WEATHER_PROVIDER == "mock":
        from django.core.exceptions import ImproperlyConfigured

        if not settings.ALLOW_MOCK_PROVIDERS:
            raise ImproperlyConfigured("Mock weather provider is disabled in production.")
        from devtools.mock_providers import mock_fetch_batch

        return mock_fetch_batch, "Mock weather (synthetic)"
    from .open_meteo import fetch_batch

    return fetch_batch, "Open-Meteo"


def _key(provider_name: str, k: tuple[float, float]) -> str:
    slug = "".join(ch for ch in provider_name.lower() if ch.isalnum())[:20]
    return f"wx_{slug}_{k[0]:.2f}_{k[1]:.2f}"


def build_weather_book(points: list[tuple[float, float]], until_epoch: int, now: Optional[float] = None) -> WeatherBook:
    """points: (lat, lon) in priority order. Returns series covering now-3h .. until (horizon-capped)."""
    now = time.time() if now is None else now
    fetch, provider_name = _get_fetcher()
    now_hour = int(now // HOUR * HOUR)
    hours_needed = math.ceil(max(0, until_epoch - now_hour) / HOUR) + 2
    forecast_hours = min(MAX_FORECAST_HOURS, max(48, math.ceil(hours_needed / 24) * 24))
    coverage_target = min(until_epoch + HOUR, now_hour + (forecast_hours - 1) * HOUR)

    keys: list[tuple[float, float]] = list(dict.fromkeys(snap(lat, lon) for lat, lon in points))
    book = WeatherBook(provider=provider_name, requested_locations=len(keys),
                       horizon_end=now_hour + (MAX_FORECAST_HOURS - 1) * HOUR)
    if len(keys) > settings.MAX_WEATHER_LOCATIONS:
        for k in keys[settings.MAX_WEATHER_LOCATIONS:]:
            book.series[k] = None
            book.failures[k] = NOT_REQUESTED
        keys = keys[: settings.MAX_WEATHER_LOCATIONS]

    todo = []
    for k in keys:
        cached: Optional[PointSeries] = cache.get(_key(provider_name, k))
        if cached and cached.times and cached.times[0] <= now_hour - HOUR and cached.times[-1] >= coverage_target:
            book.series[k] = cached
            book.cached_locations += 1
        else:
            todo.append(k)

    chunks = [todo[i: i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]

    def run(chunk):
        try:
            return chunk, fetch(chunk, forecast_hours), None
        except ProviderError as exc:
            logger.warning("weather batch of %d failed: %s", len(chunk), exc)
            return chunk, None, exc

    if chunks:
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(chunks))) as pool:
            for chunk, result, exc in pool.map(run, chunks):
                if result is None:
                    for k in chunk:
                        book.series[k] = None
                        book.failures[k] = PROVIDER_ERROR
                    continue
                for k, s in zip(chunk, result):
                    book.series[k] = s
                    book.fetched_locations += 1
                    cache.set(_key(provider_name, k), s, settings.WEATHER_CACHE_TTL_S)
    return book
