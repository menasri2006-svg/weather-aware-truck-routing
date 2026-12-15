"""Checkpoint spacing along road geometry and arrival-time calculation."""
from datetime import datetime, timedelta, timezone

import pytest

from geo.checkpoints import (
    ETA_SEGMENT_ANNOTATIONS,
    ETA_UNIFORM,
    RouteTimeline,
    checkpoint_distances,
    generate_checkpoints,
)
from geo.geometry import METERS_PER_MILE, haversine_m
from routing.models import NormalizedRoute

DEP = datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc)


def l_shaped_route(with_annotations=True):
    """East 0.5 deg along the equator, then north 0.5 deg: a bent road, not a straight line."""
    coords = [[0.0, 0.0]] + [[0.05 * i, 0.0] for i in range(1, 11)] + [[0.5, 0.05 * i] for i in range(1, 11)]
    seg_d = [haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]
    # First leg is a fast highway (30 m/s), second leg slow (10 m/s).
    seg_t = [d / 30.0 if i < 10 else d / 10.0 for i, d in enumerate(seg_d)]
    return NormalizedRoute(
        coords=coords, distance_m=sum(seg_d), duration_s=sum(seg_t), summary="test",
        seg_distances_m=seg_d if with_annotations else None,
        seg_durations_s=seg_t if with_annotations else None,
    )


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_distances_every_interval_plus_destination(interval):
    d = checkpoint_distances(123.4, interval)
    assert d[0] == 0 and d[-1] == 123.4
    assert all(b - a == pytest.approx(interval) for a, b in zip(d[:-2], d[1:-1]))
    assert 0 < d[-1] - d[-2] <= interval


def test_exact_multiple_has_no_duplicate_destination():
    assert checkpoint_distances(50.0, 25) == [0.0, 25.0, 50.0]


def test_checkpoints_follow_route_geometry_not_straight_line():
    route = l_shaped_route()
    tl = RouteTimeline(route)
    total = tl.total_mi
    assert total == pytest.approx(route.distance_m / METERS_PER_MILE)
    cps = generate_checkpoints(tl, 10, DEP)
    # Every checkpoint lies on one of the two legs (lat==0 or lon==0.5), never on the diagonal.
    for cp in cps:
        assert cp.lat == pytest.approx(0, abs=1e-9) or cp.lon == pytest.approx(0.5, abs=1e-9)
    # Road distance of the checkpoint matches the geometry.
    cp = cps[2]  # 20 miles along the first (east) leg
    assert haversine_m([0, 0], [cp.lon, cp.lat]) / METERS_PER_MILE == pytest.approx(20, rel=1e-3)


def test_eta_uses_segment_durations():
    route = l_shaped_route()
    tl = RouteTimeline(route)
    assert tl.eta_method == ETA_SEGMENT_ANNOTATIONS
    cps = generate_checkpoints(tl, 10, DEP)
    first_leg_mi = route.seg_distances_m[0] * 10 / METERS_PER_MILE
    fast = [c for c in cps if 0 < c.distance_mi <= first_leg_mi]
    # On the fast leg ETA offset = distance / 30 m/s.
    for c in fast:
        assert c.eta_offset_s == pytest.approx(c.distance_mi * METERS_PER_MILE / 30.0, rel=1e-6)
    assert cps[-1].eta_offset_s == pytest.approx(route.duration_s)
    assert cps[-1].eta_utc == DEP + timedelta(seconds=route.duration_s)
    # Monotonic arrival times.
    assert all(b.eta_utc >= a.eta_utc for a, b in zip(cps, cps[1:]))


def test_uniform_interpolation_when_only_total_duration():
    route = l_shaped_route(with_annotations=False)
    tl = RouteTimeline(route)
    assert tl.eta_method == ETA_UNIFORM
    cps = generate_checkpoints(tl, 10, DEP)
    for c in cps:
        assert c.eta_offset_s == pytest.approx(c.distance_mi / tl.total_mi * route.duration_s, rel=1e-6)


def test_mismatched_annotations_fall_back_to_uniform():
    route = l_shaped_route()
    route.seg_durations_s = route.seg_durations_s[:-1]
    assert RouteTimeline(route).eta_method == ETA_UNIFORM


def test_distance_at_time_inverse():
    tl = RouteTimeline(l_shaped_route())
    for d in (0, 5, 17.3, tl.total_mi):
        assert tl.distance_at_time(tl.time_at(d)) == pytest.approx(d, abs=1e-6)
    assert tl.distance_at_time(tl.total_s + 1) is None


def test_invalid_interval():
    with pytest.raises(ValueError):
        checkpoint_distances(10, 0)
