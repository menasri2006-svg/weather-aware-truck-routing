from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def get_routing_provider():
    name = settings.ROUTING_PROVIDER
    if name == "osrm":
        from .osrm_like import OsrmProvider

        return OsrmProvider()
    if name == "mapbox":
        from .osrm_like import MapboxDirectionsProvider

        return MapboxDirectionsProvider()
    if name == "mock":
        if not settings.ALLOW_MOCK_PROVIDERS:
            raise ImproperlyConfigured("Mock routing provider is disabled in production.")
        from devtools.mock_providers import MockRoutingProvider

        return MockRoutingProvider()
    raise ImproperlyConfigured(f"Unknown ROUTING_PROVIDER={name!r}")
