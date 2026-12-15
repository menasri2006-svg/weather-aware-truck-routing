import pytest

from geo.geometry import (
    METERS_PER_MILE,
    destination_point,
    haversine_m,
    overlap_ratio,
    resample,
    simplify,
)


def test_haversine_known_distance():
    # One degree of latitude ~ 69.1 miles.
    assert haversine_m([0, 0], [0, 1]) / METERS_PER_MILE == pytest.approx(69.09, rel=1e-3)


def test_destination_point_roundtrip():
    p = destination_point([-87.6, 41.9], 90, 10_000)
    assert haversine_m([-87.6, 41.9], p) == pytest.approx(10_000, rel=1e-6)


def test_simplify_keeps_endpoints_and_corners():
    line = [[0, 0]] + [[i * 0.001, 0] for i in range(1, 100)] + [[0.099, 0.05]]
    out = simplify(line, 10)
    assert out[0] == [0, 0] and out[-1] == [0.099, 0.05]
    assert len(out) <= 4


def test_resample_spacing():
    pts = resample([[0, 0], [0, 1]], 10_000)
    assert len(pts) == 13  # 0..110 km every 10 km + end


def test_overlap_identical_and_disjoint():
    a = [[0, 0], [0, 1]]
    assert overlap_ratio(a, a) == pytest.approx(1.0)
    assert overlap_ratio(a, [[1, 0], [1, 1]]) == 0.0
    partial = [[0, 0], [0, 0.5], [0.5, 1.0]]
    assert 0.2 < overlap_ratio(partial, a) < 0.8
