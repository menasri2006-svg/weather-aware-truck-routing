"""Provider clients against provider-format HTTP fakes (no network)."""
import pytest
import requests
import responses
from django.test import override_settings

from core.http import ProviderError, ProviderRateLimited, ProviderTimeout, redact
from geocoding.providers import MapboxGeocoder, PhotonGeocoder
from routing.providers.osrm_like import (
    MapboxDirectionsProvider,
    NoRouteFound,
    OsrmProvider,
    normalize_osrm_routes,
)
from weather.open_meteo import fetch_batch, parse_location

from .conftest import METEO_RE, OSRM_RE, meteo_callback_factory, open_meteo_payload


def test_osrm_normalizer_concatenates_leg_annotations_and_builds_steps():
    payload = {
        "code": "Ok",
        "routes": [{
            "distance": 30.0, "duration": 3.0,
            "geometry": {"type": "LineString", "coordinates": [[0, 0], [0.0001, 0], [0.0002, 0], [0.0003, 0]]},
            "legs": [
                {"summary": "I 80", "annotation": {"distance": [10, 10], "duration": [1, 1]},
                 "steps": [{"name": "Main St", "distance": 10, "duration": 1, "maneuver": {"type": "depart", "modifier": "east"}}]},
                {"summary": "I 76", "annotation": {"distance": [10], "duration": [1]},
                 "steps": [{"name": "Elm", "distance": 10, "duration": 1, "maneuver": {"type": "turn", "modifier": "left"}},
                           {"name": "", "distance": 0, "duration": 0, "maneuver": {"type": "arrive"}}]},
            ],
        }],
    }
    [r] = normalize_osrm_routes(payload, "OSRM")
    assert r.seg_distances_m == [10, 10, 10] and r.has_valid_annotations()
    assert r.summary == "I 80, I 76"
    assert [s.instruction for s in r.steps] == ["Head east on Main St", "Turn left onto Elm", "Arrive at destination"]


def test_osrm_no_route_in_body():
    with pytest.raises(NoRouteFound):
        normalize_osrm_routes({"code": "NoRoute", "routes": []}, "OSRM")


@responses.activate
def test_osrm_request_parameters_and_alternatives():
    from .conftest import osrm_callback

    responses.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
    routes = OsrmProvider().route([[-87.6, 41.8], [-93.2, 44.9]], alternatives=True)
    assert len(routes) == 3
    q = responses.calls[0].request.url
    for p in ("overview=full", "geometries=geojson", "annotations=distance%2Cduration", "alternatives=3", "steps=true"):
        assert p in q
    assert all(r.has_valid_annotations() for r in routes)


@responses.activate
def test_osrm_http_400_no_route_maps_to_no_route_found():
    responses.add(responses.GET, OSRM_RE, json={"code": "NoRoute", "message": "Impossible route"}, status=400)
    with pytest.raises(NoRouteFound):
        OsrmProvider().route([[0, 0], [1, 1]])


@responses.activate
def test_server_error_is_retried_once_then_raised():
    responses.add(responses.GET, OSRM_RE, status=503, json={})
    with pytest.raises(ProviderError) as exc:
        OsrmProvider().route([[0, 0], [1, 1]])
    assert len(responses.calls) == 2
    assert exc.value.status == 503


@responses.activate
def test_rate_limit_and_timeout_errors():
    responses.add(responses.GET, OSRM_RE, status=429, json={})
    with pytest.raises(ProviderRateLimited):
        OsrmProvider().route([[0, 0], [1, 1]])
    responses.reset()
    responses.add(responses.GET, OSRM_RE, body=requests.Timeout())
    with pytest.raises(ProviderTimeout):
        OsrmProvider().route([[0, 0], [1, 1]])


@override_settings(MAPBOX_ACCESS_TOKEN="pk.test-token")
@responses.activate
def test_mapbox_directions_sends_token_and_truck_weight():
    from devtools.mock_providers import mock_osrm_payload

    responses.add(
        responses.GET, "https://api.mapbox.com/directions/v5/mapbox/driving/-87.600000,41.800000;-93.200000,44.900000",
        json=mock_osrm_payload([[-87.6, 41.8], [-93.2, 44.9]], True),
    )
    routes = MapboxDirectionsProvider().route([[-87.6, 41.8], [-93.2, 44.9]], alternatives=True, gross_weight_lb=75_000)
    assert len(routes) == 3
    url = responses.calls[0].request.url
    assert "access_token=pk.test-token" in url and "max_weight=34.0" in url and "alternatives=true" in url
    assert "pk.test-token" not in redact(url)


@responses.activate
def test_photon_parsing():
    responses.add(responses.GET, "https://photon.komoot.io/api/", json={"features": [
        {"geometry": {"coordinates": [-104.99, 39.74]}, "properties": {"name": "Denver", "state": "Colorado", "country": "United States"}},
        {"geometry": {"coordinates": [999, 999]}, "properties": {"name": "Broken"}},
        {"geometry": {"coordinates": [-87.6, 41.8]},
         "properties": {"name": "Depot", "housenumber": "12", "street": "Main St", "city": "Chicago"}},
    ]})
    places = PhotonGeocoder().search("den")
    assert [p.label for p in places] == ["Denver, Colorado, United States", "12 Main St, Chicago"]
    assert places[0].lat == 39.74 and places[0].lon == -104.99


@override_settings(MAPBOX_ACCESS_TOKEN="pk.x")
@responses.activate
def test_mapbox_geocoder_parsing():
    responses.add(responses.GET, "https://api.mapbox.com/search/geocode/v6/forward", json={"features": [
        {"properties": {"full_address": "Denver, Colorado, United States",
                        "coordinates": {"latitude": 39.74, "longitude": -104.99}}},
    ]})
    [p] = MapboxGeocoder().search("Denver")
    assert p.label.startswith("Denver") and p.lat == 39.74


def test_open_meteo_unit_conversion_metric_to_assessment_units():
    payload = open_meteo_payload([40.0], [-100.0], 5, metric=True, values=lambda *a: (50.0, 60.0, 0.3, 1.2, 14.0))
    s = parse_location(payload)
    assert s.wind_mph[0] == pytest.approx(50.0, rel=1e-4)
    assert s.rain_in[0] == pytest.approx(0.3, rel=1e-6)
    assert s.snow_in[0] == pytest.approx(1.2, rel=1e-6)
    assert s.temp_f[0] == pytest.approx(14.0, rel=1e-6)


@responses.activate
def test_open_meteo_batch_request_and_single_location_object():
    responses.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory())
    many = fetch_batch([(40.0, -100.0), (41.0, -101.0)], 48)
    assert len(many) == 2
    one = fetch_batch([(40.0, -100.0)], 48)  # API returns an object, not a list, for one location
    assert len(one) == 1
    url = responses.calls[0].request.url
    for p in ("wind_speed_unit=mph", "precipitation_unit=inch", "timeformat=unixtime", "forecast_hours=48",
              "latitude=40.0000%2C41.0000"):
        assert p in url


@responses.activate
def test_open_meteo_location_count_mismatch_is_an_error():
    responses.add(responses.GET, METEO_RE, json=[open_meteo_payload([1.0], [1.0], 2)])
    with pytest.raises(ProviderError):
        fetch_batch([(1.0, 1.0), (2.0, 2.0)], 48)
