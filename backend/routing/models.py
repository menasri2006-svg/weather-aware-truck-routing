"""Provider-independent route representation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# How the route was obtained - surfaced in the UI so alternatives are never
# presented as something they are not.
SOURCE_PRIMARY = "provider_primary"
SOURCE_ALTERNATIVE = "provider_alternative"
SOURCE_TOLL_FREE = "toll_free_variant"
SOURCE_VIA_POINT = "via_point_detour"

SOURCE_LABELS = {
    SOURCE_PRIMARY: "Provider's fastest route",
    SOURCE_ALTERNATIVE: "Provider alternative",
    SOURCE_TOLL_FREE: "Toll-free variant (routing API with tolls excluded)",
    SOURCE_VIA_POINT: "Via-point detour (routing API forced through an offset waypoint)",
}


@dataclass
class RouteStep:
    instruction: str
    name: str
    distance_m: float
    duration_s: float


@dataclass
class NormalizedRoute:
    coords: list[list[float]]  # full-resolution [lon, lat]
    distance_m: float
    duration_s: float
    summary: str
    seg_distances_m: Optional[list[float]] = None  # per coordinate pair, from provider annotations
    seg_durations_s: Optional[list[float]] = None
    steps: list[RouteStep] = field(default_factory=list)
    source: str = SOURCE_PRIMARY
    provider: str = ""
    via: Optional[list[float]] = None

    def has_valid_annotations(self) -> bool:
        expected = len(self.coords) - 1
        for arr in (self.seg_distances_m, self.seg_durations_s):
            if arr is None or len(arr) != expected:
                return False
            if any((v is None) or v < 0 for v in arr):
                return False
        return sum(self.seg_durations_s) > 0
