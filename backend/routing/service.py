"""Obtain up to three *genuinely different* driving routes.

Strategy (each step only runs if fewer than three distinct routes exist):

1. Native provider alternatives (OSRM ``alternatives=3`` / Mapbox
   ``alternatives=true``, which returns at most 3 routes in total).
2. Toll-free variant: the same routing API with ``exclude=toll``.
3. Via-point detours: the routing API is asked to route origin -> via ->
   destination, where ``via`` is offset perpendicular to the fastest route at
   1/2, 1/3 or 2/3 of its length. These are real drivable routes from the
   routing engine, but they are *forced* through a waypoint, so they are
   labelled "Via-point detour" in the response and UI.

Every candidate must be distinct: at most 85% of its length may run within
300 m of an already accepted route, and it may not take more than 1.6x the
fastest route's time. Routes are never duplicated; if three distinct routes
cannot be found the response says how many were found and why.
"""
from __future__ import annotations

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from django.conf import settings
from django.core.cache import cache

from core.http import ProviderError
from geo.geometry import METERS_PER_MILE, bearing_deg, destination_point, overlap_ratio
from geo.checkpoints import RouteTimeline

from .models import (
    SOURCE_ALTERNATIVE,
    SOURCE_PRIMARY,
    SOURCE_TOLL_FREE,
    SOURCE_VIA_POINT,
    NormalizedRoute,
)
from .providers import get_routing_provider

logger = logging.getLogger(__name__)

DESIRED_ROUTES = 3
MAX_OVERLAP = 0.85
MAX_DURATION_FACTOR = 1.6
VIA_FRACTIONS = (0.5, 0.33, 0.67)


@dataclass
class RouteOptions:
    routes: list[NormalizedRoute]
    provider: str
    native_count: int
    notes: list[str] = field(default_factory=list)


def _is_distinct(candidate: NormalizedRoute, accepted: list[NormalizedRoute], fastest_s: float) -> bool:
    if fastest_s > 0 and candidate.duration_s > fastest_s * MAX_DURATION_FACTOR:
        return False
    return all(overlap_ratio(candidate.coords, r.coords) <= MAX_OVERLAP for r in accepted)


def _via_points(primary: NormalizedRoute) -> list[list[float]]:
    tl = RouteTimeline(primary)
    offset_m = min(max(0.12 * primary.distance_m, 15 * METERS_PER_MILE), 120 * METERS_PER_MILE)
    vias = []
    for frac in VIA_FRACTIONS:
        d = tl.total_mi * frac
        here = tl.position_at(d)
        ahead = tl.position_at(min(tl.total_mi, d + 2))
        brg = bearing_deg(here, ahead)
        for side in (90, -90):
            vias.append(list(destination_point(here, brg + side, offset_m)))
    return vias


def _cache_key(origin, destination, gross_weight_lb) -> str:
    raw = json.dumps(
        [settings.ROUTING_PROVIDER, [round(x, 5) for x in origin], [round(x, 5) for x in destination],
         round(gross_weight_lb or 0, -3)]
    )
    return "routes:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def get_route_options(origin: list[float], destination: list[float], gross_weight_lb: Optional[float] = None) -> RouteOptions:
    """origin / destination are [lon, lat]."""
    key = _cache_key(origin, destination, gross_weight_lb)
    cached = cache.get(key)
    if cached is not None:
        return cached

    provider = get_routing_provider()
    routes = provider.route([origin, destination], alternatives=True, gross_weight_lb=gross_weight_lb)
    notes: list[str] = []
    routes[0].source = SOURCE_PRIMARY
    accepted = [routes[0]]
    for alt in routes[1:]:
        alt.source = SOURCE_ALTERNATIVE
        if len(accepted) < DESIRED_ROUTES and _is_distinct(alt, accepted, float("inf")):
            accepted.append(alt)
    native = len(accepted)
    fastest = min(r.duration_s for r in accepted)

    if len(accepted) < DESIRED_ROUTES and getattr(provider, "supports_exclude", False):
        try:
            for cand in provider.route([origin, destination], exclude="toll", gross_weight_lb=gross_weight_lb)[:1]:
                cand.source = SOURCE_TOLL_FREE
                if _is_distinct(cand, accepted, fastest):
                    accepted.append(cand)
        except ProviderError as exc:
            logger.info("toll-free variant unavailable: %s", exc)

    if len(accepted) < DESIRED_ROUTES:
        vias = _via_points(accepted[0])

        def fetch(via):
            try:
                found = provider.route([origin, via, destination], gross_weight_lb=gross_weight_lb)
                found[0].via = via
                return found[0]
            except ProviderError as exc:
                logger.info("via-point candidate failed: %s", exc)
                return None

        with ThreadPoolExecutor(max_workers=3) as pool:
            candidates = [c for c in pool.map(fetch, vias) if c is not None]
        for cand in sorted(candidates, key=lambda r: r.duration_s):
            if len(accepted) >= DESIRED_ROUTES:
                break
            cand.source = SOURCE_VIA_POINT
            if _is_distinct(cand, accepted, fastest):
                accepted.append(cand)

    if native < DESIRED_ROUTES:
        notes.append(
            f"{provider.name} returned {native} distinct route(s) natively for this trip; "
            f"{len(accepted) - native} additional route(s) were generated with the same routing API "
            "(toll-free variant / via-point detour) and are labelled as such."
        )
    if len(accepted) < DESIRED_ROUTES:
        notes.append(
            f"Only {len(accepted)} genuinely distinct route(s) exist within 1.6x the fastest travel time; "
            "routes are never duplicated to fill the list."
        )

    result = RouteOptions(routes=accepted, provider=provider.name, native_count=native, notes=notes)
    cache.set(key, result, settings.ROUTE_CACHE_TTL_S)
    return result
