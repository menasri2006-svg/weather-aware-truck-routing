"""Risk miles per segment, unknown miles, coverage and average risk."""
import pytest

from risk_engine.levels import Risk
from risk_engine.route_analysis import CheckpointRisk as C
from risk_engine.route_analysis import segment_risk, summarize_route

L, M, H, S, N = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL


def test_segment_takes_more_severe_endpoint():
    assert segment_risk(L, S) == S
    assert segment_risk(H, M) == H


def test_segment_with_unknown_endpoint_is_unknown_unless_no_travel():
    assert segment_risk(L, None) is None
    assert segment_risk(None, S) is None
    assert segment_risk(None, N) == N
    assert segment_risk(None, None) is None


def test_risk_miles_are_segment_distances_not_checkpoint_counts():
    cps = [C(0, L), C(10, S), C(20, L), C(25, L)]
    s = summarize_route(cps)
    # segments: 0-10 Severe, 10-20 Severe, 20-25 Low
    assert s.severe_miles == pytest.approx(20)
    assert s.miles_by_level["low"] == pytest.approx(5)
    assert s.checkpoint_counts["severe"] == 1  # one checkpoint, but 20 miles
    assert s.total_miles == pytest.approx(25)


def test_no_double_counting_total_equals_route_length():
    cps = [C(0, L), C(10, M), C(20, H), C(30, S), C(40, N), C(43.7, L)]
    s = summarize_route(cps)
    total = sum(s.miles_by_level.values()) + s.unknown_miles
    assert total == pytest.approx(43.7)


def test_unknown_miles_and_coverage():
    cps = [C(0, L), C(10, L), C(20, None), C(30, None), C(40, L)]
    s = summarize_route(cps)
    assert s.unknown_miles == pytest.approx(30)  # 10-20, 20-30, 30-40
    assert s.known_miles == pytest.approx(10)
    assert s.coverage_pct == pytest.approx(25)
    assert s.max_risk_is_lower_bound is True
    assert s.checkpoint_counts["unknown"] == 2


def test_average_risk_is_distance_weighted_over_known_miles():
    cps = [C(0, L), C(30, L), C(40, H)]  # 30 mi Low (0) + 10 mi High (2)
    s = summarize_route(cps)
    assert s.average_risk == pytest.approx((0 * 30 + 2 * 10) / 40)


def test_average_risk_none_when_nothing_known():
    s = summarize_route([C(0, None), C(10, None)])
    assert s.average_risk is None
    assert s.coverage_pct == 0


def test_requires_ordered_checkpoints():
    with pytest.raises(ValueError):
        summarize_route([C(10, L), C(0, L)])
    with pytest.raises(ValueError):
        summarize_route([C(0, L)])
