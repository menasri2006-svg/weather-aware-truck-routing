"""Lexicographic recommendation: Severe -> High -> average risk -> travel time."""
from recommendations.ranking import RouteMetrics, rank_routes, recommend


def m(rid, severe=0.0, high=0.0, avg=0.5, dur=3600, no_travel=0.0, coverage=100.0, order=0):
    return RouteMetrics(
        route_id=rid, name=f"Route {rid}", severe_miles=severe, high_miles=high, no_travel_miles=no_travel,
        average_risk=avg, duration_s=dur, coverage_pct=coverage,
        unknown_miles=0.0 if coverage >= 100 else 10.0, provider_order=order,
    )


def ids(ranked):
    return [r.metrics.route_id for r in ranked]


def test_severe_miles_dominate_everything_else():
    ranked = rank_routes([m("A", severe=5, high=0, avg=0.1, dur=100), m("B", severe=0, high=50, avg=2.0, dur=9999)])
    assert ids(ranked) == ["B", "A"]
    assert ranked[0].deciding_factor == "severe_miles"


def test_high_miles_break_severe_tie():
    ranked = rank_routes([m("A", severe=3, high=9), m("B", severe=3, high=2)])
    assert ids(ranked) == ["B", "A"]
    assert ranked[0].deciding_factor == "high_miles"
    assert "Tied with Route A on Severe miles" in ranked[0].reason


def test_average_risk_breaks_high_tie():
    ranked = rank_routes([m("A", avg=0.8, dur=10), m("B", avg=0.4, dur=99999)])
    assert ids(ranked) == ["B", "A"]
    assert ranked[0].deciding_factor == "average_risk"


def test_travel_time_is_last_tiebreak():
    ranked = rank_routes([m("A", dur=7200), m("B", dur=6000), m("C", dur=6500)])
    assert ids(ranked) == ["B", "C", "A"]
    assert ranked[0].deciding_factor == "duration"


def test_float_noise_is_not_a_win():
    ranked = rank_routes([m("A", severe=10.00001, dur=100, order=0), m("B", severe=10.0, dur=200, order=1)])
    assert ids(ranked) == ["A", "B"]  # severe tied at 0.1 mi precision -> decided by time
    assert ranked[0].deciding_factor == "duration"


def test_no_travel_route_never_beats_eligible_route():
    ranked = rank_routes([m("A", no_travel=1, severe=0, dur=10), m("B", severe=200, high=300, avg=3.0, dur=99999)])
    assert ids(ranked) == ["B", "A"]
    assert ranked[1].eligible is False
    rec = recommend(ranked)
    assert rec.status == "recommended" and rec.route_id == "B"
    assert any("Route A" in q for q in rec.qualifiers)


def test_all_routes_no_travel_means_no_safe_option():
    ranked = rank_routes([m("A", no_travel=12), m("B", no_travel=3)])
    rec = recommend(ranked)
    assert rec.status == "no_safe_option"
    assert rec.route_id is None
    assert ids(ranked) == ["B", "A"]  # still ordered: fewest No Travel miles first


def test_incomplete_forecast_qualifies_recommendation():
    rec = recommend(rank_routes([m("A", coverage=60), m("B", coverage=60, dur=9999)]))
    assert rec.status == "recommended"
    assert rec.confidence == "low"
    assert any("not treated as safe" in q for q in rec.qualifiers)


def test_ranking_is_deterministic_on_full_tie():
    a, b = m("A", order=1), m("B", order=0)
    assert ids(rank_routes([a, b])) == ["B", "A"]
    assert ids(rank_routes([b, a])) == ["B", "A"]


def test_every_route_gets_an_explanation():
    ranked = rank_routes([m("A", severe=1), m("B", high=4), m("C", avg=1.0)])
    assert all(r.reason for r in ranked)
    assert [r.rank for r in ranked] == [1, 2, 3]
