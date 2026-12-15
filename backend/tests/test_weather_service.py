"""Forecast time interpolation, horizon handling, batching, caching and failures."""
import time

import pytest
import responses
from django.test import override_settings

from weather.open_meteo import PointSeries
from weather.service import (
    BEYOND_HORIZON,
    NOT_REQUESTED,
    OK,
    PROVIDER_ERROR,
    build_weather_book,
    sample_series,
)

from .conftest import METEO_RE, meteo_callback_factory

H = 3600
T0 = 1_800_000_000 // H * H


def series():
    times = [T0 + i * H for i in range(4)]
    return PointSeries(
        times=times,
        wind_mph=[10.0, 30.0, 50.0, None],
        gust_mph=[15.0, 40.0, 60.0, None],
        rain_in=[0.0, 0.2, 0.6, 0.1],  # preceding-hour totals
        snow_in=[0.0, 0.0, 0.0, 0.0],
        temp_f=[30.0, 32.0, 34.0, 36.0],
    )


def test_wind_is_linearly_interpolated_to_arrival_time():
    s = sample_series(series(), T0 + H + 1800)  # halfway between 30 and 50
    assert s.wind_mph == pytest.approx(40.0)
    assert s.wind_hours == (T0 + H, T0 + 2 * H)
    assert s.valid_time == T0 + H + 1800


def test_precipitation_uses_the_hour_bucket_containing_arrival():
    # 01:30 lies in the bucket (01:00, 02:00], labelled 02:00 -> 0.6 in/hr
    s = sample_series(series(), T0 + H + 1800)
    assert s.rain_in_hr == 0.6 and s.precip_hour_ending == T0 + 2 * H
    # exactly 02:00 belongs to the same bucket
    assert sample_series(series(), T0 + 2 * H).rain_in_hr == 0.6
    assert sample_series(series(), T0 + 2 * H).wind_mph == 50.0


def test_arrival_beyond_forecast_horizon_is_unavailable_not_current_weather():
    s = sample_series(series(), T0 + 10 * H)
    assert s.status == BEYOND_HORIZON
    assert s.wind_mph is None and s.rain_in_hr is None


def test_missing_values_are_not_substituted():
    s = sample_series(series(), T0 + 2 * H + 1800)  # wind at 03:00 is None
    assert s.wind_mph is None and s.status != OK


def test_failed_location():
    assert sample_series(None, T0).status == PROVIDER_ERROR


@responses.activate
def test_batches_of_100_and_cache_reuse():
    responses.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory())
    pts = [(30 + i * 0.1, -100.0) for i in range(250)]
    until = int(time.time()) + 30 * H
    book = build_weather_book(pts, until)
    assert len(responses.calls) == 3  # 100 + 100 + 50
    assert book.fetched_locations == 250
    book2 = build_weather_book(pts, until)
    assert len(responses.calls) == 3  # served from cache, no new upstream calls
    assert book2.cached_locations == 250


@responses.activate
def test_failed_batch_only_affects_its_locations():
    good = meteo_callback_factory()
    state = {"n": 0}

    def flaky(request):
        state["n"] += 1
        if state["n"] <= 2:  # first batch fails on both attempts (request + one retry)
            return 503, {}, "{}"
        return good(request)

    responses.add_callback(responses.GET, METEO_RE, callback=flaky)
    pts = [(30 + i * 0.1, -100.0) for i in range(150)]
    with override_settings():
        from weather import service

        service.MAX_PARALLEL = 1
        try:
            book = build_weather_book(pts, int(time.time()) + 10 * H)
        finally:
            service.MAX_PARALLEL = 4
    statuses = [book.sample(lat, lon, int(time.time()) + H).status for lat, lon in pts]
    assert statuses.count(PROVIDER_ERROR) == 100
    assert statuses.count(OK) == 50


@override_settings(MAX_WEATHER_LOCATIONS=10)
@responses.activate
def test_quota_guard_marks_excess_points_unrequested():
    responses.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory())
    pts = [(30 + i * 0.1, -100.0) for i in range(15)]
    book = build_weather_book(pts, int(time.time()) + 5 * H)
    assert book.sample(*pts[-1], int(time.time()) + H).status == NOT_REQUESTED
    assert book.sample(*pts[0], int(time.time()) + H).status == OK
