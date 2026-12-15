"""Deterministic, explainable route ranking.

Priority order from the assessment (lexicographic, NOT weighted):

    1. Fewest Severe miles
    2. Fewest High miles
    3. Lowest average risk
    4. Shortest travel time

Safety gate applied before the four keys: a route with any No Travel miles is
never ranked above a route without them (tier 1 vs tier 0). Inside the No
Travel tier, fewer No Travel miles ranks first. Within the eligible tier every
route has 0 No Travel miles, so the order is exactly the assessment's four keys.

Comparison precision: miles are compared at 0.1 mi, average risk at 0.001,
travel time at 1 s, so float noise cannot invent a winner. Final tie-break is
the provider's route order (stable) so results are fully deterministic.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional, Sequence


@dataclass(frozen=True)
class RouteMetrics:
    route_id: str
    name: str
    severe_miles: float
    high_miles: float
    no_travel_miles: float
    average_risk: Optional[float]
    duration_s: float
    coverage_pct: float
    unknown_miles: float
    provider_order: int


@dataclass
class RankedRoute:
    metrics: RouteMetrics
    rank: int
    eligible: bool
    reason: str
    deciding_factor: Optional[str]
    notes: list[str] = field(default_factory=list)


def _miles(x: float) -> float:
    return round(x, 1)


def _avg(x: Optional[float]) -> float:
    return math.inf if x is None else round(x, 3)


def ranking_key(m: RouteMetrics) -> tuple:
    return (
        1 if _miles(m.no_travel_miles) > 0 else 0,
        _miles(m.no_travel_miles),
        _miles(m.severe_miles),
        _miles(m.high_miles),
        _avg(m.average_risk),
        round(m.duration_s),
        m.provider_order,
    )


def _fmt_duration(seconds: float) -> str:
    minutes = int(round(seconds / 60.0))
    h, mnt = divmod(minutes, 60)
    return f"{h} h {mnt:02d} min" if h else f"{mnt} min"


def _fmt_avg(x: Optional[float]) -> str:
    return "unknown" if x is None else f"{x:.2f}"


_FACTORS = ("no_travel", "no_travel_miles", "severe_miles", "high_miles", "average_risk", "duration")
_TIE_LABELS = {
    "no_travel_miles": "No Travel miles",
    "severe_miles": "Severe miles",
    "high_miles": "High miles",
    "average_risk": "average risk",
}


def deciding_factor(better: RouteMetrics, worse: RouteMetrics) -> Optional[str]:
    """First ranking key on which ``better`` beats ``worse`` (None if identical)."""
    kb, kw = ranking_key(better), ranking_key(worse)
    for idx, factor in enumerate(_FACTORS):
        if kb[idx] != kw[idx]:
            return factor
    return None


def _advantage(factor: Optional[str], better: RouteMetrics, worse: RouteMetrics) -> str:
    """Phrase completing '<better> has ...', always naming the route it beats."""
    w = worse.name
    if factor == "no_travel":
        return f"no No Travel miles ({w} has {worse.no_travel_miles:.1f})"
    if factor == "no_travel_miles":
        return f"fewer No Travel miles than {w} ({better.no_travel_miles:.1f} vs {worse.no_travel_miles:.1f})"
    if factor == "severe_miles":
        return f"fewer Severe miles than {w} ({better.severe_miles:.1f} vs {worse.severe_miles:.1f})"
    if factor == "high_miles":
        return f"fewer High miles than {w} ({better.high_miles:.1f} vs {worse.high_miles:.1f})"
    if factor == "average_risk":
        return (
            f"a lower average risk than {w} ({_fmt_avg(better.average_risk)} vs {_fmt_avg(worse.average_risk)})"
        )
    if factor == "duration":
        diff = worse.duration_s - better.duration_s
        return f"a shorter drive time than {w} ({_fmt_duration(better.duration_s)}, {_fmt_duration(diff)} faster)"
    return f"metrics identical to {w}; the provider's route order is the final tie-break"


def _ties(factor: Optional[str], other: RouteMetrics) -> str:
    order = ["no_travel_miles", "severe_miles", "high_miles", "average_risk", "duration"]
    if factor not in order:
        return ""
    tied = [_TIE_LABELS[f] for f in order[: order.index(factor)] if f != "no_travel_miles" or other.no_travel_miles > 0]
    if not tied:
        return ""
    joined = tied[0] if len(tied) == 1 else ", ".join(tied[:-1]) + " and " + tied[-1]
    return f"Tied with {other.name} on {joined}. "


def rank_routes(metrics: Sequence[RouteMetrics]) -> list[RankedRoute]:
    ordered = sorted(metrics, key=ranking_key)
    ranked: list[RankedRoute] = []
    for i, m in enumerate(ordered):
        eligible = _miles(m.no_travel_miles) == 0
        notes: list[str] = []
        if not eligible:
            notes.append(f"Contains {m.no_travel_miles:.1f} No Travel miles - not a safe option at this departure time.")
        if m.unknown_miles > 0.05:
            notes.append(
                f"{m.unknown_miles:.1f} mi ({100 - m.coverage_pct:.0f}%) have no usable forecast; "
                "metrics cover known miles only."
            )

        if len(ordered) == 1:
            factor, reason = None, "Only route available for this trip."
        elif i == 0:
            other = ordered[1]
            factor = deciding_factor(m, other)
            reason = f"{_ties(factor, other)}{m.name} has {_advantage(factor, m, other)}."
        else:
            above = ordered[i - 1]
            factor = deciding_factor(above, m)
            reason = f"{_ties(factor, above)}{above.name} ranks higher with {_advantage(factor, above, m)}."
        ranked.append(RankedRoute(m, i + 1, eligible, reason, factor, notes))
    return ranked


@dataclass
class Recommendation:
    status: str  # "recommended" | "no_safe_option" | "no_routes"
    route_id: Optional[str]
    headline: str
    explanation: str
    confidence: str  # "high" | "medium" | "low"
    qualifiers: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def recommend(ranked: Sequence[RankedRoute]) -> Recommendation:
    if not ranked:
        return Recommendation("no_routes", None, "No routes available", "", "low", [])
    top = ranked[0]
    m = top.metrics
    qualifiers: list[str] = []

    if m.coverage_pct >= 99.95:
        confidence = "high"
    elif m.coverage_pct >= 75:
        confidence = "medium"
    else:
        confidence = "low"
    if m.unknown_miles > 0.05:
        qualifiers.append(
            f"Forecast covers {m.coverage_pct:.0f}% of {m.name}; {m.unknown_miles:.1f} mi have no usable "
            "forecast (outside the forecast horizon or missing). Unknown miles are not treated as safe."
        )
    coverages = [r.metrics.coverage_pct for r in ranked]
    if max(coverages) - min(coverages) > 10:
        qualifiers.append(
            "Forecast coverage differs between routes by more than 10 percentage points; "
            "compare their unknown miles before relying on the ranking."
        )

    if not top.eligible:
        return Recommendation(
            status="no_safe_option",
            route_id=None,
            headline="No safe route at this departure time",
            explanation=(
                "Every route crosses No Travel conditions. "
                f"{m.name} has the fewest No Travel miles ({m.no_travel_miles:.1f} mi) but is NOT recommended. "
                "Consider delaying departure or reducing load."
            ),
            confidence=confidence,
            qualifiers=qualifiers,
        )

    excluded = [r.metrics.name for r in ranked if not r.eligible]
    if excluded:
        qualifiers.append("Excluded because of No Travel segments: " + ", ".join(excluded) + ".")
    return Recommendation(
        status="recommended",
        route_id=m.route_id,
        headline=f"Recommended: {m.name}",
        explanation=top.reason,
        confidence=confidence,
        qualifiers=qualifiers,
    )
