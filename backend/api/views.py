"""Thin HTTP layer: validate input, call services, return JSON."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.db import connection
from rest_framework.response import Response
from rest_framework.views import APIView

from geocoding.providers import search_places
from risk_engine.assess import WeatherSample, assess
from weather.service import build_weather_book

from .errors import error_response
from .pipeline import Location, TripInputError, TripRequest, analyze_trip
from .serializers import AnalyzeRequestSerializer, ForecastQuerySerializer, GeocodeQuerySerializer


class HealthView(APIView):
    throttle_classes = []

    def get(self, request):
        db_ok = True
        try:
            connection.ensure_connection()
        except Exception:  # pragma: no cover - depends on infra
            db_ok = False
        mock = "mock" in (settings.ROUTING_PROVIDER, settings.WEATHER_PROVIDER, settings.GEOCODING_PROVIDER)
        return Response({
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "providers": {
                "routing": settings.ROUTING_PROVIDER,
                "geocoding": settings.GEOCODING_PROVIDER,
                "weather": settings.WEATHER_PROVIDER,
            },
            "mock_providers": mock,
            "time": datetime.now(timezone.utc).isoformat(),
        })


class GeocodeView(APIView):
    throttle_scope = "geocode"

    def get(self, request):
        s = GeocodeQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        places = search_places(s.validated_data["q"], s.validated_data["limit"])
        return Response({"results": [p.to_dict() for p in places]})


def _resolve(loc: dict, field: str) -> Location:
    if loc.get("lat") is not None:
        return Location(loc["label"], loc["lat"], loc["lon"])
    found = search_places(loc["label"], limit=1)
    if not found:
        raise TripInputError(field, f"Could not find a location matching '{loc['label']}'.")
    return Location(found[0].label, found[0].lat, found[0].lon)


class AnalyzeView(APIView):
    throttle_scope = "analyze"

    def post(self, request):
        s = AnalyzeRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        try:
            req = TripRequest(
                origin=_resolve(v["origin"], "origin"),
                destination=_resolve(v["destination"], "destination"),
                departure_local=datetime.combine(v["departure_date"], v["departure_time"]),
                load_lb=float(v["load_lb"]),
                interval_mi=int(v["interval_mi"]),
            )
            return Response(analyze_trip(req))
        except TripInputError as exc:
            return error_response("invalid_input", exc.message, 400, {exc.field: exc.message})


class ForecastView(APIView):
    """Hourly forecast for one point (served from the same cache as /analyze)."""

    throttle_scope = "forecast"

    def get(self, request):
        s = ForecastQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        now = datetime.now(timezone.utc)
        start = (v.get("start") or now).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        if start < now - timedelta(hours=2):
            return error_response("invalid_input", "start must not be more than 2 hours in the past.", 400,
                                  {"start": "Too far in the past."})
        hours = [int((start + timedelta(hours=h)).timestamp()) for h in range(v["hours"] + 1)]
        book = build_weather_book([(v["lat"], v["lon"])], hours[-1])
        rows = []
        for t in hours:
            smp = book.sample(v["lat"], v["lon"], t)
            a = assess(WeatherSample(smp.wind_mph, smp.rain_in_hr, smp.snow_in_hr), 0)
            rows.append({
                "time": datetime.fromtimestamp(t, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
                "status": smp.status,
                "wind_mph": smp.wind_mph, "gust_mph": smp.gust_mph,
                "rain_in_hr": smp.rain_in_hr, "snow_in_hr": smp.snow_in_hr, "temp_f": smp.temp_f,
                "weather_risk": a.to_dict()["weather_risk"],
            })
        return Response({"lat": v["lat"], "lon": v["lon"], "provider": book.provider, "hours": rows})
