"""Call the REAL configured providers once each and report what came back.

    python manage.py verify_integrations

This is the only place the project claims a real integration works: run it
on a machine with internet access. Mocked unit/integration tests never count
as real-API verification.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from django.conf import settings
from django.core.management.base import BaseCommand

from geocoding.providers import get_geocoder
from routing.providers import get_routing_provider
from weather.open_meteo import fetch_batch


class Command(BaseCommand):
    help = "Verify live connectivity and response formats of the configured routing, geocoding and weather APIs."

    def _run(self, name, fn):
        started = time.monotonic()
        try:
            detail = fn()
        except Exception as exc:  # report every failure, never hide it
            self.stdout.write(self.style.ERROR(f"FAIL  {name}: {type(exc).__name__}: {exc}"))
            return False
        ms = (time.monotonic() - started) * 1000
        self.stdout.write(self.style.SUCCESS(f"PASS  {name} ({ms:.0f} ms): {detail}"))
        return True

    def handle(self, *args, **opts):
        if "mock" in (settings.ROUTING_PROVIDER, settings.GEOCODING_PROVIDER, settings.WEATHER_PROVIDER):
            self.stdout.write(self.style.WARNING("Mock providers are configured - unset them to verify real APIs."))
        results = []

        def geocode():
            g = get_geocoder()
            places = g.search("Chicago, IL", limit=3)
            assert places, "no results"
            return f"{g.name}: '{places[0].label}' at ({places[0].lat:.4f}, {places[0].lon:.4f})"

        def route():
            p = get_routing_provider()
            routes = p.route([[-87.6298, 41.8781], [-93.2650, 44.9778]], alternatives=True)
            info = ", ".join(
                f"{r.distance_m / 1609.344:.0f} mi / {r.duration_s / 3600:.1f} h"
                f"{' (annotated)' if r.has_valid_annotations() else ' (no annotations)'}"
                for r in routes
            )
            return f"{p.name}: {len(routes)} route(s) Chicago->Minneapolis: {info}"

        def weather():
            series = fetch_batch([(41.8781, -87.6298), (44.9778, -93.2650)], 48)
            s = series[0]
            now = datetime.now(timezone.utc).timestamp()
            idx = next(i for i, t in enumerate(s.times) if t >= now)
            return (
                f"Open-Meteo: {len(series)} locations, {len(s.times)} hourly steps "
                f"({datetime.fromtimestamp(s.times[0], timezone.utc):%Y-%m-%d %H:%M}Z to "
                f"{datetime.fromtimestamp(s.times[-1], timezone.utc):%Y-%m-%d %H:%M}Z); next hour Chicago: "
                f"wind {s.wind_mph[idx]} mph, rain {s.rain_in[idx]} in, snow {s.snow_in[idx]} in, {s.temp_f[idx]} F"
            )

        results.append(self._run(f"Geocoding [{settings.GEOCODING_PROVIDER}]", geocode))
        results.append(self._run(f"Routing [{settings.ROUTING_PROVIDER}]", route))
        results.append(self._run(f"Weather [{settings.WEATHER_PROVIDER}]", weather))
        ok = all(results)
        self.stdout.write(self.style.SUCCESS("All live integrations verified.") if ok
                          else self.style.ERROR("Some live integrations failed."))
        if not ok:
            raise SystemExit(1)
