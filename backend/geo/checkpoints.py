"""Weather checkpoints placed along the real route geometry.

Distance: cumulative road distance along the provider's full-resolution
geometry (provider per-segment distance annotations when available, otherwise
haversine per segment), scaled so the final value equals the provider's
reported route distance.

Time: cumulative provider per-segment *duration annotations* when available
(they reflect road speeds, so ETAs are not straight-line or uniform). If the
provider gives only a total duration, time is distributed proportionally to
distance (uniform average speed) and the route is flagged
``eta_method = "uniform_speed_interpolation"``. In both cases the cumulative
time is scaled so arrival at the destination equals the provider's total
duration. Within a single geometry segment (metres long) speed is constant.

ETAs are pure driving time from the routing API: no driver breaks or
hours-of-service rest stops are added (documented limitation).
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from routing.models import NormalizedRoute

from .geometry import METERS_PER_MILE, cumulative, interpolate, segment_lengths_m

ETA_SEGMENT_ANNOTATIONS = "segment_annotations"
ETA_UNIFORM = "uniform_speed_interpolation"
SUPPORTED_INTERVALS_MI = (10, 25, 50)


@dataclass
class Checkpoint:
    index: int
    kind: str  # origin | interval | destination
    distance_mi: float
    lon: float
    lat: float
    eta_offset_s: float
    eta_utc: datetime


class RouteTimeline:
    def __init__(self, route: NormalizedRoute):
        coords = route.coords
        if len(coords) < 2:
            raise ValueError("Route geometry must contain at least two coordinates.")
        self.coords = coords
        if route.has_valid_annotations():
            seg_d = list(route.seg_distances_m)
            seg_t = list(route.seg_durations_s)
            self.eta_method = ETA_SEGMENT_ANNOTATIONS
            if sum(seg_d) <= 0:
                seg_d = segment_lengths_m(coords)
        else:
            seg_d = segment_lengths_m(coords)
            total_d = sum(seg_d) or 1.0
            seg_t = [d / total_d * route.duration_s for d in seg_d]
            self.eta_method = ETA_UNIFORM

        cum_m = cumulative(seg_d)
        cum_s = cumulative(seg_t)
        geom_total_m = cum_m[-1] or 1.0
        geom_total_s = cum_s[-1] or 1.0
        d_scale = (route.distance_m / geom_total_m) if route.distance_m > 0 else 1.0
        t_scale = (route.duration_s / geom_total_s) if route.duration_s > 0 else 1.0
        self.cum_mi = [m * d_scale / METERS_PER_MILE for m in cum_m]
        self.cum_s = [s * t_scale for s in cum_s]
        self.total_mi = self.cum_mi[-1]
        self.total_s = self.cum_s[-1]

    def _locate(self, cum: list[float], value: float) -> tuple[int, float]:
        value = min(max(value, 0.0), cum[-1])
        k = bisect.bisect_right(cum, value) - 1
        k = min(max(k, 0), len(cum) - 2)
        span = cum[k + 1] - cum[k]
        frac = 0.0 if span <= 0 else (value - cum[k]) / span
        return k, frac

    def position_at(self, distance_mi: float) -> tuple[float, float]:
        k, f = self._locate(self.cum_mi, distance_mi)
        return interpolate(self.coords[k], self.coords[k + 1], f)

    def time_at(self, distance_mi: float) -> float:
        k, f = self._locate(self.cum_mi, distance_mi)
        return self.cum_s[k] + f * (self.cum_s[k + 1] - self.cum_s[k])

    def distance_at_time(self, elapsed_s: float) -> Optional[float]:
        """Road distance reached after ``elapsed_s`` of driving; None once arrived."""
        if elapsed_s < 0:
            return 0.0
        if elapsed_s > self.total_s:
            return None
        k, f = self._locate(self.cum_s, elapsed_s)
        return self.cum_mi[k] + f * (self.cum_mi[k + 1] - self.cum_mi[k])


def checkpoint_distances(total_mi: float, interval_mi: float) -> list[float]:
    if interval_mi <= 0:
        raise ValueError("interval_mi must be positive")
    out = []
    d = 0.0
    k = 0
    while d < total_mi - 1e-6:
        out.append(d)
        k += 1
        d = k * interval_mi  # multiply, never accumulate, to avoid float drift
    out.append(total_mi)
    return out


def generate_checkpoints(
    timeline: RouteTimeline, interval_mi: float, departure_utc: datetime
) -> list[Checkpoint]:
    distances = checkpoint_distances(timeline.total_mi, interval_mi)
    cps: list[Checkpoint] = []
    last = len(distances) - 1
    for i, d in enumerate(distances):
        lon, lat = timeline.position_at(d)
        offset = timeline.time_at(d)
        kind = "origin" if i == 0 else ("destination" if i == last else "interval")
        cps.append(
            Checkpoint(
                index=i,
                kind=kind,
                distance_mi=d,
                lon=lon,
                lat=lat,
                eta_offset_s=offset,
                eta_utc=departure_utc + timedelta(seconds=offset),
            )
        )
    return cps
