"""Geodesic helpers operating on [lon, lat] coordinate lists (GeoJSON order)."""
from __future__ import annotations

import math
from typing import Iterable, Sequence

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_MILE = 1609.344

Coord = Sequence[float]  # (lon, lat)


def haversine_m(a: Coord, b: Coord) -> float:
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def segment_lengths_m(coords: Sequence[Coord]) -> list[float]:
    return [haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]


def cumulative(values: Iterable[float]) -> list[float]:
    out = [0.0]
    total = 0.0
    for v in values:
        total += v
        out.append(total)
    return out


def bearing_deg(a: Coord, b: Coord) -> float:
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def destination_point(origin: Coord, bearing: float, distance_m: float) -> tuple[float, float]:
    lon1, lat1 = math.radians(origin[0]), math.radians(origin[1])
    brg = math.radians(bearing)
    d = distance_m / EARTH_RADIUS_M
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(d) * math.cos(lat1), math.cos(d) - math.sin(lat1) * math.sin(lat2)
    )
    lon = (math.degrees(lon2) + 540.0) % 360.0 - 180.0
    return (lon, math.degrees(lat2))


def interpolate(a: Coord, b: Coord, t: float) -> tuple[float, float]:
    """Linear interpolation; adequate inside a single route segment (metres long)."""
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def simplify(coords: Sequence[Coord], tolerance_m: float = 25.0) -> list[list[float]]:
    """Iterative Douglas-Peucker in a local equirectangular projection.

    Used only for the geometry sent to the browser; all distance / checkpoint
    maths uses the full-resolution provider geometry.
    """
    n = len(coords)
    if n <= 2:
        return [list(c) for c in coords]
    mean_lat = math.radians(sum(c[1] for c in coords) / n)
    kx = math.cos(mean_lat) * EARTH_RADIUS_M * math.pi / 180.0
    ky = EARTH_RADIUS_M * math.pi / 180.0
    pts = [(c[0] * kx, c[1] * ky) for c in coords]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_m * tolerance_m
    while stack:
        i, j = stack.pop()
        ax, ay = pts[i]
        bx, by = pts[j]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best, idx = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                qx, qy = ax + t * dx, ay + t * dy
                d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 > best:
                best, idx = d2, k
        if best > tol2 and idx != -1:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [[round(coords[k][0], 6), round(coords[k][1], 6)] for k in range(n) if keep[k]]


def resample(coords: Sequence[Coord], spacing_m: float) -> list[tuple[float, float]]:
    """Points every ``spacing_m`` metres along the polyline (plus the end)."""
    if not coords:
        return []
    out = [tuple(coords[0])]
    carry = 0.0
    for a, b in zip(coords, coords[1:]):
        seg = haversine_m(a, b)
        if seg <= 0:
            continue
        pos = spacing_m - carry
        while pos <= seg:
            out.append(interpolate(a, b, pos / seg))
            pos += spacing_m
        carry = seg - (pos - spacing_m)
    if out[-1] != tuple(coords[-1]):
        out.append(tuple(coords[-1]))
    return out


class _GridIndex:
    """Bucket points into ~cell_m cells for fast "is any point near" checks."""

    def __init__(self, points: Iterable[Coord], cell_m: float):
        self.cell_deg = cell_m / 111_320.0
        self.cells: dict[tuple[int, int], list[Coord]] = {}
        for p in points:
            self.cells.setdefault(self._key(p), []).append(p)

    def _key(self, p: Coord) -> tuple[int, int]:
        return (int(math.floor(p[0] / self.cell_deg)), int(math.floor(p[1] / self.cell_deg)))

    def near(self, p: Coord, radius_m: float) -> bool:
        kx, ky = self._key(p)
        reach = 1 + int(radius_m / (self.cell_deg * 111_320.0 * max(0.2, math.cos(math.radians(p[1])))))
        for dx in range(-reach, reach + 1):
            for dy in range(-1, 2):
                for q in self.cells.get((kx + dx, ky + dy), ()):
                    if haversine_m(p, q) <= radius_m:
                        return True
        return False


def overlap_ratio(candidate: Sequence[Coord], reference: Sequence[Coord], tolerance_m: float = 300.0) -> float:
    """Share of the candidate's length that runs within ``tolerance_m`` of the reference."""
    cand = resample(candidate, 1000.0)
    ref = resample(reference, 150.0)
    if not cand or not ref:
        return 0.0
    index = _GridIndex(ref, cell_m=max(tolerance_m, 300.0))
    hits = sum(1 for p in cand if index.near(p, tolerance_m))
    return hits / len(cand)
