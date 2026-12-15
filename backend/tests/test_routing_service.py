"""Three genuine route alternatives and the documented fallback."""
import json
from urllib.parse import parse_qs, unquote, urlsplit

import responses

from devtools.mock_providers import mock_osrm_payload
from routing.models import SOURCE_ALTERNATIVE, SOURCE_PRIMARY, SOURCE_TOLL_FREE, SOURCE_VIA_POINT
from routing.service import get_route_options

from .conftest import OSRM_RE, osrm_callback

O, D = [-87.6298, 41.8781], [-93.2650, 44.9778]


def _points(url):
    path = unquote(urlsplit(url).path.split("/driving/")[1])
    return [[float(x) for x in p.split(",")] for p in path.split(";")]


@responses.activate
def test_three_native_alternatives_need_no_fallback():
    responses.add_callback(responses.GET, OSRM_RE, callback=osrm_callback)
    opts = get_route_options(O, D)
    assert len(opts.routes) == 3
    assert [r.source for r in opts.routes] == [SOURCE_PRIMARY, SOURCE_ALTERNATIVE, SOURCE_ALTERNATIVE]
    assert len(responses.calls) == 1
    assert opts.notes == []


@responses.activate
def test_single_native_route_uses_labelled_fallbacks_from_the_routing_api():
    def one_route(request):
        q = parse_qs(urlsplit(request.url).query)
        pts = _points(request.url)
        payload = mock_osrm_payload(pts, alternatives=False, exclude=q.get("exclude", [None])[0])
        return 200, {}, json.dumps(payload)

    responses.add_callback(responses.GET, OSRM_RE, callback=one_route)
    opts = get_route_options(O, D)
    sources = [r.source for r in opts.routes]
    assert sources[0] == SOURCE_PRIMARY
    assert SOURCE_TOLL_FREE in sources
    assert sources.count(SOURCE_VIA_POINT) == 1
    assert len(opts.routes) == 3
    assert opts.native_count == 1
    assert any("returned 1 distinct route" in n for n in opts.notes)
    via = next(r for r in opts.routes if r.source == SOURCE_VIA_POINT)
    assert via.via is not None
    # Every via request went through the routing API with 3 waypoints.
    assert any(len(_points(c.request.url)) == 3 for c in responses.calls)


@responses.activate
def test_duplicate_routes_are_never_returned_as_alternatives():
    """Provider returns the same geometry for everything -> one route + an honest note."""
    single = mock_osrm_payload([O, D], alternatives=False)
    dup = {"code": "Ok", "routes": [single["routes"][0], single["routes"][0], single["routes"][0]]}
    responses.add(responses.GET, OSRM_RE, json=dup)
    opts = get_route_options(O, D)
    assert len(opts.routes) == 1
    assert any("never duplicated" in n for n in opts.notes)
