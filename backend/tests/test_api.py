"""End-to-end API tests with provider-format HTTP fakes (no network)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import responses
from rest_framework.test import APIClient

from .conftest import METEO_RE, OSRM_RE, calm_values, meteo_callback_factory

CHI = {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298}
DEN = {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9903}


def local_departure(hours_from_now=2.0, tz="America/Chicago"):
    t = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    loc = t.astimezone(ZoneInfo(tz))
    return loc.strftime("%Y-%m-%d"), loc.strftime("%H:%M")


def body(**over):
    d, t = local_departure()
    b = {"origin": CHI, "destination": DEN, "departure_date": d, "departure_time": t, "load_lb": 42000, "interval_mi": 25}
    b.update(over)
    return b


@pytest.fixture
def client():
    return APIClient()


def post(client, payload):
    return client.post("/api/routes/analyze/", payload, format="json")


def test_health(client, db):
    r = client.get("/api/health/")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.json()["providers"]["routing"] == "osrm"


def test_geocode_autocomplete(client, fake_http):
    r = client.get("/api/geocode/autocomplete/", {"q": "Chicago"})
    assert r.status_code == 200
    assert r.json()["results"][0]["label"] == "Chicago, Illinois, United States"
    client.get("/api/geocode/autocomplete/", {"q": "Chicago"})
    photon_calls = [c for c in fake_http.calls if "photon" in c.request.url]
    assert len(photon_calls) == 1  # second call served from cache


def test_geocode_query_too_short(client):
    r = client.get("/api/geocode/autocomplete/", {"q": "ch"})
    assert r.status_code == 400 and "q" in r.json()["error"]["fields"]


def test_analyze_happy_path_structure(client, fake_http):
    r = post(client, body())
    assert r.status_code == 200, r.content
    data = r.json()
    assert len(data["routes"]) == 3
    assert sorted(rt["ranking"]["rank"] for rt in data["routes"]) == [1, 2, 3]
    assert data["data_sources"] == {**data["data_sources"], "routing": "OSRM", "weather": "Open-Meteo", "mock": False}
    rec = data["recommendation"]
    assert rec["status"] in ("recommended", "no_safe_option")
    for rt in data["routes"]:
        cps = rt["checkpoints"]
        assert cps[0]["distance_mi"] == 0 and cps[0]["kind"] == "origin"
        assert cps[-1]["kind"] == "destination"
        gaps = [b["distance_mi"] - a["distance_mi"] for a, b in zip(cps[:-2], cps[1:-1])]
        assert all(g == pytest.approx(25, abs=0.02) for g in gaps)
        assert rt["eta_method"] == "segment_annotations"
        assert len(rt["positions"]) == 49
        miles = sum(rt["risk"]["miles_by_level"].values()) + rt["risk"]["unknown_miles"]
        assert miles == pytest.approx(cps[-1]["distance_mi"], abs=0.05)
        for cp in cps:
            assert cp["weather"]["valid_time"] == cp["eta_utc"]  # weather is for the arrival time
    hm = data["heatmap"]
    assert len(hm["hours"]) == 49 and len(hm["points"]) == len(hm["risk"]) == len(hm["wind"])
    assert all(len(row) == 49 for row in hm["risk"])


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_sampling_interval(client, fake_http, interval):
    r = post(client, body(interval_mi=interval))
    assert r.status_code == 200
    cps = r.json()["routes"][0]["checkpoints"]
    assert cps[1]["distance_mi"] == pytest.approx(interval)


def test_departure_timezone_is_origin_local_time(client, fake_http):
    d, t = local_departure(3, "America/Denver")
    r = post(client, body(origin=DEN, destination=CHI, departure_date=d, departure_time=t))
    assert r.status_code == 200
    trip = r.json()["trip"]
    assert trip["timezone"] == "America/Denver"
    dep_utc = datetime.fromisoformat(trip["departure_utc"].replace("Z", "+00:00"))
    expected = datetime.fromisoformat(f"{d}T{t}").replace(tzinfo=ZoneInfo("America/Denver"))
    assert dep_utc == expected


@pytest.mark.parametrize(
    "override,field",
    [
        ({"load_lb": -1}, "load_lb"),
        ({"load_lb": 80_001}, "load_lb"),
        ({"load_lb": "heavy"}, "load_lb"),
        ({"interval_mi": 30}, "interval_mi"),
        ({"departure_date": "2026-13-45"}, "departure_date"),
        ({"departure_time": "25:00"}, "departure_time"),
        ({"destination": CHI}, "destination"),
        ({"origin": {"label": "Somewhere", "lat": 41.0}}, "origin"),
        ({"origin": {"label": "X", "lat": 95, "lon": 0}}, "origin"),
    ],
)
def test_invalid_inputs_return_field_errors(client, override, field):
    r = post(client, body(**override))
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "invalid_input" and field in err["fields"]


def test_missing_fields(client):
    r = post(client, {})
    assert r.status_code == 400
    assert {"origin", "destination", "departure_date", "departure_time", "load_lb"} <= set(r.json()["error"]["fields"])


def test_past_departure_rejected(client, fake_http):
    d, t = local_departure(-3)
    r = post(client, body(departure_date=d, departure_time=t))
    assert r.status_code == 400
    assert "past" in r.json()["error"]["fields"]["departure"]


def test_far_future_departure_rejected(client, fake_http):
    d, t = local_departure(24 * 20)
    r = post(client, body(departure_date=d, departure_time=t))
    assert r.status_code == 400 and "departure" in r.json()["error"]["fields"]


def test_label_only_locations_are_geocoded_server_side(client, fake_http):
    r = post(client, body(origin={"label": "Chicago"}))
    assert r.status_code == 200
    assert r.json()["trip"]["origin"]["label"] == "Chicago, Illinois, United States"


def test_routing_provider_outage_returns_clean_502(client):
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, OSRM_RE, status=503, json={})
        rsps.add(responses.GET, OSRM_RE, status=503, json={})
        r = post(client, body())
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "provider_error"


def test_no_route_returns_422(client):
    with responses.RequestsMock() as rsps:
        rsps.add(responses.GET, OSRM_RE, status=400, json={"code": "NoRoute", "message": "Impossible route"})
        r = post(client, body())
    assert r.status_code == 422 and r.json()["error"]["code"] == "no_route"


def test_weather_outage_gives_unknown_risk_never_safe(client):
    from .conftest import osrm_callback

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
        rsps.add(responses.GET, METEO_RE, status=500, json={})
        r = post(client, body())
    assert r.status_code == 200
    data = r.json()
    for rt in data["routes"]:
        assert rt["risk"]["coverage_pct"] == 0
        assert rt["risk"]["unknown_miles"] > 0
        assert rt["risk"]["miles_by_level"]["low"] == 0
        assert all(cp["risk"]["adjusted_risk"] == "unknown" for cp in rt["checkpoints"])
    assert data["recommendation"]["confidence"] == "low"
    assert data["recommendation"]["qualifiers"]


def test_calm_weather_all_low_and_fastest_route_wins(client):
    from .conftest import osrm_callback

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
        rsps.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory(values=calm_values))
        r = post(client, body())
    data = r.json()
    routes = data["routes"]
    assert all(rt["risk"]["max_risk"] == "low" for rt in routes)
    assert routes[0]["duration_s"] == min(rt["duration_s"] for rt in routes)
    assert routes[0]["ranking"]["deciding_factor"] == "duration"
    assert data["recommendation"]["route_id"] == routes[0]["id"]


def test_extreme_wind_everywhere_means_no_safe_option(client):
    from .conftest import osrm_callback

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
        rsps.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory(values=lambda *a: (60, 70, 0, 0, 40)))
        r = post(client, body())
    data = r.json()
    assert data["recommendation"]["status"] == "no_safe_option"
    assert data["recommendation"]["route_id"] is None
    assert all(not rt["ranking"]["eligible"] for rt in data["routes"])


def test_load_rule_visible_in_checkpoints(client):
    from .conftest import osrm_callback

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
        rsps.add_callback(responses.GET, METEO_RE, callback=meteo_callback_factory(values=lambda *a: (47, 55, 0, 0, 40)))
        heavy = post(client, body(load_lb=30_001)).json()
        exact = post(client, body(load_lb=30_000)).json()
    cp = heavy["routes"][0]["checkpoints"][1]["risk"]
    assert cp["weather_risk"] == "severe" and cp["adjusted_risk"] == "no_travel" and cp["load_adjusted"]
    cp2 = exact["routes"][0]["checkpoints"][1]["risk"]
    assert cp2["weather_risk"] == "severe" and cp2["adjusted_risk"] == "severe"


def test_forecast_endpoint(client, fake_http):
    r = client.get("/api/weather/forecast/", {"lat": 41.0, "lon": -95.0, "hours": 6})
    assert r.status_code == 200
    rows = r.json()["hours"]
    assert len(rows) == 7 and rows[0]["status"] == "ok"


def test_quota_guard_spreads_unknowns_across_routes(client, fake_http, settings):
    settings.MAX_WEATHER_LOCATIONS = 60
    data = post(client, body(interval_mi=10)).json()
    unknown = [rt["risk"]["checkpoint_counts"]["unknown"] for rt in data["routes"]]
    known = [len(rt["checkpoints"]) - u for rt, u in zip(data["routes"], unknown)]
    assert sum(unknown) > 0
    assert min(known) > 0 and max(known) - min(known) <= 3  # interleaved, not one route starved
    assert data["recommendation"]["qualifiers"]
