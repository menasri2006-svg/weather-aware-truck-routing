"""Real third-party API checks. Skipped by default; run with `pytest -m live`.

These need outbound internet access (and MAPBOX_ACCESS_TOKEN if you set the
Mapbox providers). They are deliberately separate from the mocked suite.
"""
import time

import pytest

from geocoding.providers import PhotonGeocoder
from routing.providers.osrm_like import OsrmProvider
from weather.open_meteo import fetch_batch

pytestmark = pytest.mark.live


def test_live_photon():
    places = PhotonGeocoder().search("Denver, Colorado")
    assert places and abs(places[0].lat - 39.74) < 1


def test_live_osrm_alternatives_and_annotations():
    routes = OsrmProvider().route([[-87.6298, 41.8781], [-93.2650, 44.9778]], alternatives=True)
    assert routes and all(r.has_valid_annotations() for r in routes)
    assert 300 < routes[0].distance_m / 1609.344 < 500


def test_live_open_meteo_units_and_horizon():
    series = fetch_batch([(41.88, -87.63), (39.74, -104.99)], 72)
    assert len(series) == 2
    s = series[0]
    assert s.times[-1] - time.time() > 60 * 3600
    assert all(v is None or 0 <= v < 150 for v in s.wind_mph)
