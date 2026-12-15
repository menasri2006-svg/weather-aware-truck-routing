"""Settings for the automated test suite: deterministic, no network, no secrets."""
import os

os.environ.setdefault("DJANGO_DEBUG", "false")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret")
os.environ["ROUTING_PROVIDER"] = "osrm"
os.environ["GEOCODING_PROVIDER"] = "photon"
os.environ["WEATHER_PROVIDER"] = "open_meteo"
os.environ.pop("MAPBOX_ACCESS_TOKEN", None)
os.environ.pop("OPEN_METEO_API_KEY", None)

from .settings import *  # noqa: E402,F401,F403

SECURE_SSL_REDIRECT = False
ALLOWED_HOSTS = ["testserver", "localhost"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}}
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"analyze": "1000/min", "geocode": "1000/min", "forecast": "1000/min"}}  # noqa: F405
ALLOW_MOCK_PROVIDERS = True
