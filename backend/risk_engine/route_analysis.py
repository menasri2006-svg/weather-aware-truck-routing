"""Route-level risk analysis: risk miles, coverage, average risk, hazards.

Segment method (documented in README):

* Checkpoints are ordered by road distance from the origin. The road between
  two adjacent checkpoints is one *segment*; segment miles are
  ``d[i+1] - d[i]``, so every mile is counted exactly once.
* Segment risk = the MORE SEVERE of its two endpoint risks. We do not know
  where between two forecasts the conditions change, so the worse condition
  is assumed for the whole segment (conservative, never averages a hazard away).
* If either endpoint is unknown the segment is *unknown* - its miles are
  reported as unknown-weather miles, not as safe - unless the known endpoint
  is already No Travel (nothing could make that segment safer).
* Average risk = distance-weighted mean risk score (Low=0 ... No Travel=4)
  over known miles only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

from .levels import ALL_LEVELS, UNKNOWN_KEY, Risk, risk_key


@dataclass(frozen=True)
class CheckpointRisk:
    distance_mi: float
    risk: Optional[Risk]


def segment_risk(a: Optional[Risk], b: Optional[Risk]) -> Optional[Risk]:
    if a is not None and b is not None:
        return max(a, b)
    known = a if a is not None else b
    if known == Risk.NO_TRAVEL:
        return Risk.NO_TRAVEL
    return None


@dataclass
class Segment:
    start_mi: float
    end_mi: float
    risk: Optional[Risk]

    @property
    def miles(self) -> float:
        return self.end_mi - self.start_mi


@dataclass
class RouteRiskSummary:
    total_miles: float
    miles_by_level: dict[str, float]
    unknown_miles: float
    known_miles: float
    coverage_pct: float
    average_risk: Optional[float]
    max_risk: Optional[Risk]
    max_risk_is_lower_bound: bool
    checkpoint_counts: dict[str, int]
    segments: list[Segment] = field(default_factory=list)

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[Risk.SEVERE.key]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[Risk.HIGH.key]

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[Risk.NO_TRAVEL.key]

    def to_dict(self) -> dict:
        return {
            "total_miles": round(self.total_miles, 2),
            "miles_by_level": {k: round(v, 2) for k, v in self.miles_by_level.items()},
            "severe_miles": round(self.severe_miles, 2),
            "high_miles": round(self.high_miles, 2),
            "no_travel_miles": round(self.no_travel_miles, 2),
            "unknown_miles": round(self.unknown_miles, 2),
            "known_miles": round(self.known_miles, 2),
            "coverage_pct": round(self.coverage_pct, 1),
            "average_risk": None if self.average_risk is None else round(self.average_risk, 3),
            "max_risk": risk_key(self.max_risk),
            "max_risk_is_lower_bound": self.max_risk_is_lower_bound,
            "checkpoint_counts": self.checkpoint_counts,
            "segments": [
                {"start_mi": round(s.start_mi, 2), "end_mi": round(s.end_mi, 2), "risk": risk_key(s.risk)}
                for s in self.segments
            ],
        }


def summarize_route(checkpoints: Sequence[CheckpointRisk]) -> RouteRiskSummary:
    if len(checkpoints) < 2:
        raise ValueError("A route needs at least an origin and a destination checkpoint.")
    for prev, cur in zip(checkpoints, checkpoints[1:]):
        if cur.distance_mi < prev.distance_mi:
            raise ValueError("Checkpoints must be ordered by distance from origin.")

    miles = {lvl.key: 0.0 for lvl in ALL_LEVELS}
    unknown = 0.0
    weighted = 0.0
    segments: list[Segment] = []
    for a, b in zip(checkpoints, checkpoints[1:]):
        seg = Segment(a.distance_mi, b.distance_mi, segment_risk(a.risk, b.risk))
        segments.append(seg)
        if seg.risk is None:
            unknown += seg.miles
        else:
            miles[seg.risk.key] += seg.miles
            weighted += int(seg.risk) * seg.miles

    total = checkpoints[-1].distance_mi - checkpoints[0].distance_mi
    known = total - unknown
    counts = {lvl.key: 0 for lvl in ALL_LEVELS}
    counts[UNKNOWN_KEY] = 0
    for cp in checkpoints:
        counts[risk_key(cp.risk)] += 1

    known_cps = [cp.risk for cp in checkpoints if cp.risk is not None]
    return RouteRiskSummary(
        total_miles=total,
        miles_by_level=miles,
        unknown_miles=unknown,
        known_miles=known,
        coverage_pct=(known / total * 100.0) if total > 0 else 0.0,
        average_risk=(weighted / known) if known > 1e-9 else None,
        max_risk=max(known_cps) if known_cps else None,
        max_risk_is_lower_bound=counts[UNKNOWN_KEY] > 0,
        checkpoint_counts=counts,
        segments=segments,
    )
