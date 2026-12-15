"""Trip analysis orchestration: route -> checkpoints -> weather -> risk -> ranking.

Each step lives in its own module; this file only wires them together and
shapes the API response.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from django.conf import settings
from django.core.cache import cache

from geo.checkpoints import RouteTimeline, generate_checkpoints
from geo.geometry import METERS_PER_MILE, bearing_deg, destination_point, simplify
from geo.timezones import localize, tz_at
from recommendations.ranking import RouteMetrics, rank_routes, recommend
from risk_engine.assess import WeatherSample, assess
from risk_engine.levels import Risk
from risk_engine.route_analysis import CheckpointRisk, summarize_route
from risk_engine.thresholds import classify_rain, classify_snow, classify_wind
from routing.models import SOURCE_LABELS
from routing.service import get_route_options
from weather.service import OK, build_weather_book

logger = logging.getLogger(__name__)

SLIDER_HOURS = 48
MAX_PAST_DEPARTURE = timedelta(hours=1)
MAX_FUTURE_DEPARTURE = timedelta(days=14)
CORRIDOR_OFFSET_MI = 20.0
HEATMAP_GRID_DEG = 0.1  # ~11 km: bounds payload size on long, densely sampled trips
ROUTE_NAMES = "ABCDEFG"


class TripInputError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


@dataclass
class Location:
    label: str
    lat: float
    lon: float


@dataclass
class TripRequest:
    origin: Location
    destination: Location
    departure_local: datetime  # naive wall-clock time at the origin
    load_lb: float
    interval_mi: int


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_epoch(t: float) -> str:
    return _iso(datetime.fromtimestamp(t, tz=timezone.utc))


def _r(x: Optional[float], nd: int) -> Optional[float]:
    return None if x is None else round(x, nd)


def resolve_departure(req: TripRequest, now: datetime):
    tz = tz_at(req.origin.lat, req.origin.lon)
    dep_local = localize(req.departure_local, tz)
    dep_utc = dep_local.astimezone(timezone.utc)
    if dep_utc < now - MAX_PAST_DEPARTURE:
        raise TripInputError(
            "departure",
            f"Departure {dep_local:%Y-%m-%d %H:%M} {dep_local.tzname()} is in the past. "
            "Forecast-based routing needs a departure no more than 1 hour ago.",
        )
    if dep_utc > now + MAX_FUTURE_DEPARTURE:
        raise TripInputError(
            "departure",
            "Departure must be within 14 days: weather forecasts are only available ~16 days ahead.",
        )
    return tz, dep_local, dep_utc


def _corridor_points(tl: RouteTimeline, spacing_mi: float) -> list[tuple[float, float]]:
    pts = []
    d = spacing_mi / 2
    while d < tl.total_mi:
        here = tl.position_at(d)
        brg = bearing_deg(here, tl.position_at(min(tl.total_mi, d + 1)))
        for side in (90, -90):
            lon, lat = destination_point(here, brg + side, CORRIDOR_OFFSET_MI * METERS_PER_MILE)
            pts.append((lat, lon))
        d += spacing_mi
    return pts


def _hazards(checkpoints: list[dict], load_lb: float) -> list[dict]:
    """Peak wind / rain / snow at Moderate or worse, plus load-rule escalations."""
    out = []
    specs = (
        ("wind_mph", "Wind", "mph", classify_wind, 0),
        ("rain_in_hr", "Rain", "in/hr", classify_rain, 2),
        ("snow_in_hr", "Snow", "in/hr", classify_snow, 2),
    )
    for key, label, unit, classify, nd in specs:
        best = None
        for cp in checkpoints:
            v = cp["weather"][key]
            if v is not None and (best is None or v > best["weather"][key]):
                best = cp
        if best is None:
            continue
        level = classify(best["weather"][key])
        if level is not None and level >= Risk.MODERATE:
            out.append({
                "type": label.lower(),
                "level": level.key,
                "value": best["weather"][key],
                "text": f"{label} up to {best['weather'][key]:.{nd}f} {unit} ({level.label}) near mile "
                        f"{best['distance_mi']:.0f}",
                "checkpoint_index": best["index"],
            })
    escalated = [
        cp for cp in checkpoints if cp["risk"]["load_adjusted"] and cp["risk"]["adjusted_risk"] != "unknown"
    ]
    if escalated:
        out.append({
            "type": "load",
            "level": max(Risk[cp["risk"]["adjusted_risk"].upper()] for cp in escalated).key,
            "value": len(escalated),
            "text": f"Load of {load_lb:,.0f} lb raised wind risk at {len(escalated)} checkpoint(s)",
            "checkpoint_index": escalated[0]["index"],
        })
    unknown = [cp for cp in checkpoints if cp["risk"]["adjusted_risk"] == "unknown"]
    if unknown:
        reasons = sorted({cp["weather"]["status"] for cp in unknown})
        out.append({
            "type": "unknown",
            "level": "unknown",
            "value": len(unknown),
            "text": f"No usable forecast at {len(unknown)} checkpoint(s) ({', '.join(reasons)})",
            "checkpoint_index": unknown[0]["index"],
        })
    order = {"no_travel": 0, "severe": 1, "high": 2, "moderate": 3, "low": 4, "unknown": 5}
    return sorted(out, key=lambda h: order.get(h["level"], 9))


def _request_key(req: TripRequest) -> str:
    raw = json.dumps([
        round(req.origin.lat, 5), round(req.origin.lon, 5), round(req.destination.lat, 5),
        round(req.destination.lon, 5), req.departure_local.isoformat(), round(req.load_lb, 1), req.interval_mi,
        settings.ROUTING_PROVIDER, settings.WEATHER_PROVIDER,
    ])
    return "analysis:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def analyze_trip(req: TripRequest, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    trip_tz, dep_local, dep_utc = resolve_departure(req, now)

    key = _request_key(req)
    cached = cache.get(key)
    if cached is not None:
        return cached

    started = time.monotonic()
    gross = req.load_lb + settings.TRUCK_TARE_WEIGHT_LB
    options = get_route_options(
        [req.origin.lon, req.origin.lat], [req.destination.lon, req.destination.lat], gross_weight_lb=gross
    )

    dep_epoch = int(dep_utc.timestamp())
    timelines = [RouteTimeline(r) for r in options.routes]
    route_cps = [generate_checkpoints(tl, req.interval_mi, dep_utc) for tl in timelines]

    # Weather points in priority order: checkpoints first (interleaved across routes so a
    # quota cut-off never starves one route), then corridor context for the heatmap.
    cp_points = [
        (cps[i].lat, cps[i].lon)
        for i in range(max(len(c) for c in route_cps))
        for cps in route_cps
        if i < len(cps)
    ]
    corridor_spacing = max(float(req.interval_mi), 30.0)
    corridor = [p for tl in timelines for p in _corridor_points(tl, corridor_spacing)]
    last_eta = max(cps[-1].eta_utc for cps in route_cps)
    until = int(max(last_eta, dep_utc + timedelta(hours=SLIDER_HOURS)).timestamp()) + 3600
    book = build_weather_book(cp_points + corridor, until, now=now.timestamp())

    routes_out = []
    metrics = []
    for idx, (route, tl, cps) in enumerate(zip(options.routes, timelines, route_cps)):
        rid = f"route-{idx + 1}"
        name = f"Route {ROUTE_NAMES[idx]}"
        cp_dicts = []
        risks = []
        for cp in cps:
            s = book.sample(cp.lat, cp.lon, int(cp.eta_utc.timestamp()))
            a = assess(WeatherSample(s.wind_mph, s.rain_in_hr, s.snow_in_hr), req.load_lb)
            risks.append(CheckpointRisk(cp.distance_mi, a.effective_risk))
            cp_tz = tz_at(cp.lat, cp.lon)
            cp_dicts.append({
                "index": cp.index,
                "kind": cp.kind,
                "distance_mi": round(cp.distance_mi, 2),
                "lat": round(cp.lat, 5),
                "lon": round(cp.lon, 5),
                "eta_utc": _iso(cp.eta_utc),
                "eta_offset_s": round(cp.eta_offset_s),
                "tz": cp_tz.key,
                "weather": {
                    "wind_mph": _r(s.wind_mph, 1),
                    "gust_mph": _r(s.gust_mph, 1),
                    "rain_in_hr": _r(s.rain_in_hr, 3),
                    "snow_in_hr": _r(s.snow_in_hr, 3),
                    "temp_f": _r(s.temp_f, 1),
                    "valid_time": _iso_epoch(s.valid_time),
                    "status": s.status,
                    "wind_source_hours": [_iso_epoch(h) for h in s.wind_hours] if s.wind_hours else None,
                    "precip_hour_ending": _iso_epoch(s.precip_hour_ending) if s.precip_hour_ending else None,
                    "lead_hours": round((s.valid_time - now.timestamp()) / 3600, 1),
                },
                "risk": a.to_dict(),
            })
        summary = summarize_route(risks)
        metrics.append(RouteMetrics(
            route_id=rid, name=name, severe_miles=summary.severe_miles, high_miles=summary.high_miles,
            no_travel_miles=summary.no_travel_miles, average_risk=summary.average_risk,
            duration_s=route.duration_s, coverage_pct=summary.coverage_pct,
            unknown_miles=summary.unknown_miles, provider_order=idx,
        ))
        positions = []
        for h in range(SLIDER_HOURS + 1):
            d = tl.distance_at_time(h * 3600)
            if d is None:
                positions.append(None)
            else:
                lon, lat = tl.position_at(d)
                positions.append([round(lon, 5), round(lat, 5), round(d, 1)])
        arrival = dep_utc + timedelta(seconds=route.duration_s)
        routes_out.append({
            "id": rid,
            "name": name,
            "provider_order": idx,
            "source": route.source,
            "source_label": SOURCE_LABELS.get(route.source, route.source),
            "via": route.via,
            "summary": route.summary or "",
            "distance_mi": round(route.distance_m / METERS_PER_MILE, 1),
            "duration_s": round(route.duration_s),
            "departure_utc": _iso(dep_utc),
            "arrival_utc": _iso(arrival),
            "eta_method": tl.eta_method,
            "geometry": simplify(route.coords, 25.0),
            "risk": summary.to_dict(),
            "hazards": _hazards(cp_dicts, req.load_lb),
            "steps": [
                {"instruction": s.instruction, "name": s.name, "distance_mi": round(s.distance_m / METERS_PER_MILE, 2),
                 "duration_s": round(s.duration_s)}
                for s in route.steps[:400]
            ],
            "checkpoints": cp_dicts,
            "positions": positions,
        })

    ranked = rank_routes(metrics)
    by_id = {r.metrics.route_id: r for r in ranked}
    for r in routes_out:
        rk = by_id[r["id"]]
        r["ranking"] = {
            "rank": rk.rank, "eligible": rk.eligible, "reason": rk.reason,
            "deciding_factor": rk.deciding_factor, "notes": rk.notes,
        }
    routes_out.sort(key=lambda r: r["ranking"]["rank"])
    rec = recommend(ranked)

    # Heatmap: checkpoint + corridor points, deduplicated on a 0.05 deg grid.
    seen = set()
    hm_points, hm_kind = [], []
    for kind, pts in ((0, cp_points), (1, corridor)):
        for lat, lon in pts:
            k = (round(lat / HEATMAP_GRID_DEG), round(lon / HEATMAP_GRID_DEG))
            if k in seen:
                continue
            seen.add(k)
            hm_points.append((lat, lon))
            hm_kind.append(kind)
    hours = [dep_epoch + h * 3600 for h in range(SLIDER_HOURS + 1)]
    hm_risk, hm_wind, hm_rain, hm_snow = [], [], [], []
    for lat, lon in hm_points:
        rr, ww, ra, sn = [], [], [], []
        for t in hours:
            s = book.sample(lat, lon, t)
            a = assess(WeatherSample(s.wind_mph, s.rain_in_hr, s.snow_in_hr), req.load_lb)
            rr.append(-1 if a.effective_risk is None else int(a.effective_risk))
            ww.append(_r(s.wind_mph, 1))
            ra.append(_r(s.rain_in_hr, 3))
            sn.append(_r(s.snow_in_hr, 3))
        hm_risk.append(rr)
        hm_wind.append(ww)
        hm_rain.append(ra)
        hm_snow.append(sn)

    mock = "mock" in (settings.ROUTING_PROVIDER, settings.WEATHER_PROVIDER, settings.GEOCODING_PROVIDER)
    result = {
        "trip": {
            "origin": req.origin.__dict__,
            "destination": req.destination.__dict__,
            "departure_local": dep_local.strftime("%Y-%m-%dT%H:%M"),
            "departure_utc": _iso(dep_utc),
            "timezone": trip_tz.key,
            "load_lb": req.load_lb,
            "interval_mi": req.interval_mi,
        },
        "data_sources": {
            "routing": options.provider,
            "weather": book.provider,
            "geocoding": settings.GEOCODING_PROVIDER,
            "mock": mock,
            "weather_locations": book.requested_locations,
            "weather_locations_fetched": book.fetched_locations,
            "weather_locations_cached": book.cached_locations,
            "forecast_horizon_end_utc": _iso_epoch(book.horizon_end) if book.horizon_end else None,
        },
        "notes": options.notes,
        "routes": routes_out,
        "recommendation": rec.to_dict(),
        "heatmap": {
            "description": (
                "Point forecasts from the weather provider at route checkpoints and at 20-mile corridor "
                "offsets, evaluated hourly from departure. Rendered as an interpolated visualization - not radar."
            ),
            "hours": [_iso_epoch(t) for t in hours],
            "points": [[round(lon, 4), round(lat, 4)] for lat, lon in hm_points],
            "kind": hm_kind,
            "risk": hm_risk,
            "wind": hm_wind,
            "rain": hm_rain,
            "snow": hm_snow,
        },
        "generated_at": _iso(now),
        "elapsed_ms": round((time.monotonic() - started) * 1000),
    }
    cache.set(key, result, 300)
    logger.info(
        "analyzed trip: %d routes, %d weather locations (%d fetched), %d ms",
        len(routes_out), book.requested_locations, book.fetched_locations, result["elapsed_ms"],
    )
    return result


__all__ = ["analyze_trip", "TripRequest", "Location", "TripInputError", "OK"]
