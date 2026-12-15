"""SYNTHETIC providers for offline development and automated tests ONLY.

Nothing here is real routing, geocoding or weather data. These providers are
selected only with ROUTING_PROVIDER=mock / GEOCODING_PROVIDER=mock /
WEATHER_PROVIDER=mock, are refused in production (DEBUG off) unless
ALLOW_MOCK_PROVIDERS=true, and every API response / UI view built from them
carries ``data_sources.mock = true`` and a "SYNTHETIC DATA" banner.

The mock router emits OSRM-format JSON so the real normaliser is exercised.
"""
from __future__ import annotations

import math
import time
from typing import Optional

from geo.geometry import METERS_PER_MILE, haversine_m
from geocoding.providers import Place
from routing.providers.osrm_like import normalize_osrm_routes
from weather.open_meteo import PointSeries

# ----------------------------------------------------------------------------- routing


def _curve(points: list[list[float]], bend: float, spacing_m: float = 900.0) -> list[list[float]]:
    """Smooth synthetic road through the given waypoints with a lateral bend."""
    out: list[list[float]] = []
    for a, b in zip(points, points[1:]):
        dist = haversine_m(a, b)
        n = max(8, int(dist / spacing_m))
        dx, dy = b[0] - a[0], b[1] - a[1]
        px, py = -dy, dx  # perpendicular
        for i in range(n + (1 if b is points[-1] else 0)):
            t = i / n
            lateral = bend * math.sin(math.pi * t) + 0.012 * math.sin(t * 23.0) * (1 - abs(2 * t - 1))
            out.append([round(a[0] + dx * t + px * lateral, 6), round(a[1] + dy * t + py * lateral, 6)])
    return out


def _osrm_route(coords: list[list[float]], label: str, speed_factor: float) -> dict:
    seg_d = [haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]
    total = sum(seg_d)
    seg_t = []
    run = 0.0
    for d in seg_d:
        urban = run < 12_000 or total - run < 12_000
        speed = (14.0 if urban else 28.5) * speed_factor  # m/s (~31 / ~64 mph)
        seg_t.append(d / speed)
        run += d
    steps = [
        {"name": f"{label} Access Rd", "distance": 12_000, "duration": 860, "maneuver": {"type": "depart", "modifier": "east"}},
        {"name": f"Interstate {label}", "distance": max(0.0, total - 24_000), "duration": max(0.0, sum(seg_t) - 1700),
         "maneuver": {"type": "on ramp", "modifier": "slight right"}},
        {"name": f"{label} Exit", "distance": 12_000, "duration": 840, "maneuver": {"type": "off ramp", "modifier": "right"}},
        {"name": "", "distance": 0, "duration": 0, "maneuver": {"type": "arrive"}},
    ]
    return {
        "geometry": {"type": "LineString", "coordinates": coords},
        "distance": total,
        "duration": sum(seg_t),
        "legs": [{
            "summary": f"Interstate {label} (synthetic)",
            "annotation": {"distance": seg_d, "duration": seg_t},
            "steps": steps,
        }],
    }


def mock_osrm_payload(points: list[list[float]], alternatives: bool, exclude: Optional[str] = None) -> dict:
    variants = [(0.0, "A1", 1.0), (0.16, "B2", 0.97), (-0.13, "C3", 0.95)]
    if exclude == "toll":
        variants = [(0.06, "T4", 0.92)]
    elif not alternatives:
        variants = variants[:1]
    routes = [_osrm_route(_curve(points, bend), label, f) for bend, label, f in variants]
    return {"code": "Ok", "routes": routes, "waypoints": []}


class MockRoutingProvider:
    name = "Mock routing (synthetic)"
    supports_exclude = True

    def route(self, points, *, alternatives: bool = False, exclude: Optional[str] = None, gross_weight_lb=None):
        pts = [list(map(float, p)) for p in points]
        return normalize_osrm_routes(mock_osrm_payload(pts, alternatives and len(pts) == 2, exclude), self.name)


# ----------------------------------------------------------------------------- geocoding

_PLACES = [
    ("Chicago, Illinois, United States", 41.8781, -87.6298),
    ("Denver, Colorado, United States", 39.7392, -104.9903),
    ("Dallas, Texas, United States", 32.7767, -96.7970),
    ("Kansas City, Missouri, United States", 39.0997, -94.5786),
    ("Minneapolis, Minnesota, United States", 44.9778, -93.2650),
    ("Omaha, Nebraska, United States", 41.2565, -95.9345),
    ("St. Louis, Missouri, United States", 38.6270, -90.1994),
    ("Indianapolis, Indiana, United States", 39.7684, -86.1581),
    ("Memphis, Tennessee, United States", 35.1495, -90.0490),
    ("Atlanta, Georgia, United States", 33.7490, -84.3880),
    ("Salt Lake City, Utah, United States", 40.7608, -111.8910),
    ("Cheyenne, Wyoming, United States", 41.1400, -104.8202),
    ("Des Moines, Iowa, United States", 41.5868, -93.6250),
    ("Columbus, Ohio, United States", 39.9612, -82.9988),
    ("Detroit, Michigan, United States", 42.3314, -83.0458),
    ("Oklahoma City, Oklahoma, United States", 35.4676, -97.5164),
]


class MockGeocoder:
    name = "Mock geocoder (synthetic)"

    def search(self, query: str, limit: int = 6, bias=None) -> list[Place]:
        q = query.lower().strip()
        hits = [p for p in _PLACES if q in p[0].lower()]
        return [Place(label=f"{label} [MOCK]", lat=lat, lon=lon, kind="city") for label, lat, lon in hits[:limit]]


# ----------------------------------------------------------------------------- weather


def _mock_values(lat: float, lon: float, hours_from_t0: float) -> tuple[float, float, float, float, float]:
    """A synthetic winter storm drifting east-north-east across the central US."""
    c_lon = -101.0 + 0.42 * hours_from_t0
    c_lat = 39.3 + 0.07 * hours_from_t0
    d_km = haversine_m([lon, lat], [c_lon, c_lat]) / 1000.0
    core = math.exp(-((d_km / 330.0) ** 2))
    wind = 9.0 + 50.0 * core + 4.0 * math.sin(lon * 0.9 + hours_from_t0 / 5.0)
    gust = wind * 1.35
    liquid = 0.75 * math.exp(-((d_km / 210.0) ** 2))
    temp = 58.0 - (lat - 30.0) * 2.4 - 14.0 * core
    if temp <= 32.0:
        rain, snow = 0.0, liquid * 4.4  # ~ 10:1 snow ratio, slightly wet
    else:
        rain, snow = liquid, 0.0
    return max(0.0, wind), max(0.0, gust), rain, snow, temp


def mock_fetch_batch(points: list[tuple[float, float]], forecast_hours: int, now: Optional[float] = None) -> list[PointSeries]:
    now = time.time() if now is None else now
    t0 = int(now // 3600 * 3600)
    times = [t0 + h * 3600 for h in range(-3, forecast_hours)]
    out = []
    for lat, lon in points:
        w, g, r, s, tf = [], [], [], [], []
        for t in times:
            vals = _mock_values(lat, lon, (t - t0) / 3600.0)
            w.append(round(vals[0], 1))
            g.append(round(vals[1], 1))
            r.append(round(vals[2], 3))
            s.append(round(vals[3], 3))
            tf.append(round(vals[4], 1))
        out.append(PointSeries(times, w, g, r, s, tf, source="Mock weather (synthetic)"))
    return out


__all__ = ["MockRoutingProvider", "MockGeocoder", "mock_fetch_batch", "mock_osrm_payload", "METERS_PER_MILE"]
