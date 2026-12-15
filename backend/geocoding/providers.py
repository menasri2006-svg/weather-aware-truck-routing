"""Geocoding / autocomplete providers (Photon by default, Mapbox with a token)."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Optional

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured

from core.http import ProviderError, get_json


@dataclass
class Place:
    label: str
    lat: float
    lon: float
    kind: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _valid(lat, lon) -> bool:
    try:
        return -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180
    except (TypeError, ValueError):
        return False


class PhotonGeocoder:
    """Photon (komoot) - OpenStreetMap geocoder designed for search-as-you-type."""

    name = "Photon"

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or settings.PHOTON_BASE_URL).rstrip("/")

    def search(self, query: str, limit: int = 6, bias: Optional[tuple[float, float]] = None) -> list[Place]:
        params = {"q": query, "limit": limit, "lang": "en"}
        if bias:
            params["lat"], params["lon"] = bias
        payload = get_json(self.name, f"{self.base_url}/api/", params)
        places = []
        for f in payload.get("features") or []:
            coords = (f.get("geometry") or {}).get("coordinates") or []
            if len(coords) < 2 or not _valid(coords[1], coords[0]):
                continue
            p = f.get("properties") or {}
            parts = [p.get("name")]
            if p.get("housenumber") and p.get("street"):
                parts = [f"{p['housenumber']} {p['street']}"]
            elif p.get("street") and p.get("street") != p.get("name"):
                parts.append(p.get("street"))
            parts += [p.get("city"), p.get("state"), p.get("country")]
            label = ", ".join(dict.fromkeys(x for x in parts if x))
            if label:
                places.append(Place(label=label, lat=float(coords[1]), lon=float(coords[0]), kind=p.get("type", "")))
        return places


class MapboxGeocoder:
    """Mapbox Geocoding API v6 (forward, autocomplete)."""

    name = "Mapbox Geocoding"

    def __init__(self):
        if not settings.MAPBOX_ACCESS_TOKEN:
            raise ProviderError(self.name, "MAPBOX_ACCESS_TOKEN is not configured")

    def search(self, query: str, limit: int = 6, bias: Optional[tuple[float, float]] = None) -> list[Place]:
        params = {"q": query, "limit": limit, "autocomplete": "true", "access_token": settings.MAPBOX_ACCESS_TOKEN}
        if bias:
            params["proximity"] = f"{bias[1]},{bias[0]}"
        payload = get_json(self.name, f"{settings.MAPBOX_BASE_URL.rstrip('/')}/search/geocode/v6/forward", params)
        places = []
        for f in payload.get("features") or []:
            p = f.get("properties") or {}
            c = p.get("coordinates") or {}
            lat, lon = c.get("latitude"), c.get("longitude")
            if not _valid(lat, lon):
                continue
            label = p.get("full_address") or ", ".join(x for x in (p.get("name"), p.get("place_formatted")) if x)
            places.append(Place(label=label, lat=float(lat), lon=float(lon), kind=p.get("feature_type", "")))
        return places


def get_geocoder():
    name = settings.GEOCODING_PROVIDER
    if name == "photon":
        return PhotonGeocoder()
    if name == "mapbox":
        return MapboxGeocoder()
    if name == "mock":
        if not settings.ALLOW_MOCK_PROVIDERS:
            raise ImproperlyConfigured("Mock geocoder is disabled in production.")
        from devtools.mock_providers import MockGeocoder

        return MockGeocoder()
    raise ImproperlyConfigured(f"Unknown GEOCODING_PROVIDER={name!r}")


def search_places(query: str, limit: int = 6) -> list[Place]:
    q = " ".join(query.split())[:200]
    key = "geo:" + hashlib.sha256(f"{settings.GEOCODING_PROVIDER}|{q.lower()}|{limit}".encode()).hexdigest()[:32]
    cached = cache.get(key)
    if cached is not None:
        return [Place(**p) for p in cached]
    places = get_geocoder().search(q, limit=limit)
    cache.set(key, [p.to_dict() for p in places], settings.GEOCODE_CACHE_TTL_S)
    return places
