"""OSRM and Mapbox Directions providers.

Mapbox Directions v5 returns the OSRM response schema (routes[].geometry,
distance, duration, legs[].annotation, legs[].steps), so one normaliser serves
both. Both are requested with ``overview=full&geometries=geojson`` and
``annotations=distance,duration`` so we get per-coordinate-pair road distance
and travel time for checkpoint ETAs.
"""
from __future__ import annotations

from typing import Optional, Sequence

from django.conf import settings

from core.http import ProviderError, get_json
from routing.models import NormalizedRoute, RouteStep

LB_PER_METRIC_TON = 2204.62


class NoRouteFound(ProviderError):
    pass


def _coords_path(points: Sequence[Sequence[float]]) -> str:
    return ";".join(f"{p[0]:.6f},{p[1]:.6f}" for p in points)


def _instruction(step: dict) -> str:
    man = step.get("maneuver") or {}
    if man.get("instruction"):  # Mapbox provides text
        return man["instruction"]
    kind = man.get("type", "")
    mod = man.get("modifier", "")
    name = step.get("name") or step.get("ref") or ""
    onto = f" onto {name}" if name else ""
    if kind == "depart":
        return f"Head {mod or 'out'}{' on ' + name if name else ''}".strip()
    if kind == "arrive":
        return "Arrive at destination"
    if kind in ("turn", "end of road"):
        return f"Turn {mod}{onto}".strip()
    if kind in ("merge",):
        return f"Merge {mod}{onto}".strip()
    if kind == "on ramp":
        return f"Take the ramp{onto}"
    if kind == "off ramp":
        return f"Take the exit{onto}"
    if kind == "fork":
        return f"Keep {mod} at the fork{onto}".strip()
    if kind in ("roundabout", "rotary", "roundabout turn"):
        exit_no = man.get("exit")
        return f"At the roundabout take exit {exit_no}{onto}" if exit_no else f"Go through the roundabout{onto}"
    if kind in ("new name", "continue", "notification"):
        return f"Continue{onto}" if onto else "Continue"
    return f"{kind.capitalize()} {mod}{onto}".strip() or "Continue"


def normalize_osrm_routes(payload: dict, provider: str) -> list[NormalizedRoute]:
    code = payload.get("code")
    if code and code != "Ok":
        if code in ("NoRoute", "NoSegment"):
            raise NoRouteFound(
                provider, code, code=code,
                user_message="No drivable route was found between these locations.",
            )
        raise ProviderError(provider, f"routing error {code}", code=code)
    routes = []
    for r in payload.get("routes") or []:
        geom = r.get("geometry") or {}
        coords = geom.get("coordinates") if isinstance(geom, dict) else None
        if not coords or len(coords) < 2:
            continue
        seg_d: Optional[list[float]] = []
        seg_t: Optional[list[float]] = []
        steps: list[RouteStep] = []
        summaries: list[str] = []
        for leg in r.get("legs") or []:
            ann = leg.get("annotation") or {}
            if seg_d is not None and "distance" in ann and "duration" in ann:
                seg_d.extend(ann["distance"])
                seg_t.extend(ann["duration"])
            else:
                seg_d = seg_t = None
            if leg.get("summary"):
                summaries.append(leg["summary"])
            for st in leg.get("steps") or []:
                steps.append(
                    RouteStep(
                        instruction=_instruction(st),
                        name=st.get("name") or "",
                        distance_m=float(st.get("distance") or 0),
                        duration_s=float(st.get("duration") or 0),
                    )
                )
        routes.append(
            NormalizedRoute(
                coords=[[float(c[0]), float(c[1])] for c in coords],
                distance_m=float(r.get("distance") or 0),
                duration_s=float(r.get("duration") or 0),
                summary=", ".join(dict.fromkeys(s for s in summaries if s)),
                seg_distances_m=seg_d or None,
                seg_durations_s=seg_t or None,
                steps=steps,
                provider=provider,
            )
        )
    if not routes:
        raise NoRouteFound(provider, "empty routes", user_message="No drivable route was found between these locations.")
    return routes


def _fetch(provider: str, url: str, params: dict) -> list[NormalizedRoute]:
    try:
        payload = get_json(provider, url, params)
    except ProviderError as exc:
        if exc.code in ("NoRoute", "NoSegment"):
            raise NoRouteFound(
                provider, exc.code, code=exc.code,
                user_message="No drivable route was found between these locations.",
            ) from exc
        raise
    return normalize_osrm_routes(payload, provider)


class OsrmProvider:
    name = "OSRM"
    supports_exclude = True

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")

    def route(self, points, *, alternatives: bool = False, exclude: Optional[str] = None, gross_weight_lb=None):
        params = {
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "steps": "true",
            "alternatives": "3" if alternatives and len(points) == 2 else "false",
        }
        if exclude:
            params["exclude"] = exclude
        return _fetch(self.name, f"{self.base_url}/route/v1/driving/{_coords_path(points)}", params)


class MapboxDirectionsProvider:
    name = "Mapbox Directions"
    supports_exclude = True

    def __init__(self, token: Optional[str] = None, base_url: Optional[str] = None):
        self.token = token or settings.MAPBOX_ACCESS_TOKEN
        if not self.token:
            raise ProviderError(self.name, "MAPBOX_ACCESS_TOKEN is not configured")
        self.base_url = (base_url or settings.MAPBOX_BASE_URL).rstrip("/")

    def route(self, points, *, alternatives: bool = False, exclude: Optional[str] = None, gross_weight_lb=None):
        params = {
            "access_token": self.token,
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "steps": "true",
            "alternatives": "true" if alternatives and len(points) == 2 else "false",
        }
        if exclude:
            params["exclude"] = exclude
        if gross_weight_lb:
            # Mapbox: max_weight in metric tons (0-100); avoids roads with lower weight limits.
            params["max_weight"] = f"{min(100.0, gross_weight_lb / LB_PER_METRIC_TON):.1f}"
        return _fetch(self.name, f"{self.base_url}/directions/v5/mapbox/driving/{_coords_path(points)}", params)
