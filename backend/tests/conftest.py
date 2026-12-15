"""Deterministic HTTP fakes in the providers' real wire formats.

These exercise the production client code (URL building, parsing, unit
conversion, error handling). They are NOT verification of the real APIs -
see tests/test_live_integrations.py and `manage.py verify_integrations`.
"""
from __future__ import annotations

import math
import re
import time
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import responses
from django.core.cache import cache

from devtools.mock_providers import _mock_values, mock_osrm_payload

OSRM_RE = re.compile(r"https://router\.project-osrm\.org/route/v1/driving/.*")
METEO_RE = re.compile(r"https://api\.open-meteo\.com/v1/forecast.*")
PHOTON_RE = re.compile(r"https://photon\.komoot\.io/api/.*")


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def osrm_callback(request):
    import json

    parsed = urlsplit(request.url)
    coord_str = unquote(parsed.path.split("/driving/")[1])
    points = [[float(x) for x in pair.split(",")] for pair in coord_str.split(";")]
    q = parse_qs(parsed.query)
    alternatives = q.get("alternatives", ["false"])[0] not in ("false", "0")
    exclude = q.get("exclude", [None])[0]
    return 200, {"Content-Type": "application/json"}, json.dumps(mock_osrm_payload(points, alternatives, exclude))


def open_meteo_payload(lats, lons, forecast_hours, past_hours=3, metric=False, now=None, values=None):
    now = time.time() if now is None else now
    t0 = int(now // 3600 * 3600)
    times = [t0 + h * 3600 for h in range(-past_hours, forecast_hours)]
    out = []
    for lat, lon in zip(lats, lons):
        rows = [values(lat, lon, (t - t0) / 3600) if values else _mock_values(lat, lon, (t - t0) / 3600) for t in times]
        wind = [r[0] for r in rows]
        gust = [r[1] for r in rows]
        rain = [r[2] for r in rows]
        snow = [r[3] for r in rows]
        temp = [r[4] for r in rows]
        if metric:  # km/h, mm, cm, °C - parser must convert
            wind = [w / 0.621371 for w in wind]
            gust = [g / 0.621371 for g in gust]
            rain = [x * 25.4 for x in rain]
            snow = [x * 2.54 for x in snow]
            temp = [(t - 32) * 5 / 9 for t in temp]
        out.append({
            "latitude": lat, "longitude": lon, "utc_offset_seconds": 0, "timezone": "GMT",
            "hourly_units": {
                "time": "unixtime",
                "wind_speed_10m": "km/h" if metric else "mph",
                "wind_gusts_10m": "km/h" if metric else "mph",
                "rain": "mm" if metric else "inch",
                "showers": "mm" if metric else "inch",
                "snowfall": "cm" if metric else "inch",
                "temperature_2m": "°C" if metric else "°F",
            },
            "hourly": {
                "time": times, "wind_speed_10m": wind, "wind_gusts_10m": gust, "rain": rain,
                "showers": [0.0] * len(times), "snowfall": snow, "temperature_2m": temp,
            },
        })
    return out[0] if len(out) == 1 else out


def meteo_callback_factory(values=None, metric=False):
    import json

    def cb(request):
        q = parse_qs(urlsplit(request.url).query)
        lats = [float(x) for x in q["latitude"][0].split(",")]
        lons = [float(x) for x in q["longitude"][0].split(",")]
        fh = int(q.get("forecast_hours", ["48"])[0])
        ph = int(q.get("past_hours", ["3"])[0])
        return 200, {"Content-Type": "application/json"}, json.dumps(
            open_meteo_payload(lats, lons, fh, ph, metric=metric, values=values)
        )

    return cb


@pytest.fixture
def fake_http():
    """Activate HTTP fakes for OSRM, Open-Meteo and Photon. Yields the RequestsMock."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
        rsps.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory())
        rsps.add(
            responses.GET, PHOTON_RE,
            json={"type": "FeatureCollection", "features": [
                {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-87.6298, 41.8781]},
                 "properties": {"name": "Chicago", "state": "Illinois", "country": "United States", "type": "city"}},
            ]},
        )
        yield rsps


def calm_values(lat, lon, h):
    return (8.0, 12.0, 0.0, 0.0, 40.0)


def hour_floor(t=None):
    t = time.time() if t is None else t
    return int(math.floor(t / 3600) * 3600)
