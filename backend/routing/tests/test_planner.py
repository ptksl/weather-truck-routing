from datetime import datetime, timezone

from django.test import SimpleTestCase

from routing.services.planner import build_checkpoints, recommend
from routing.services.routes import Route

DEPART = datetime(2026, 12, 15, 8, tzinfo=timezone.utc)


def straight_route(miles: float, mph: float = 50) -> Route:
    """A due-north route sampled every mile, driven at a constant speed."""
    n = int(miles) + 1
    coords = [(30 + i / 69.0, -90.0) for i in range(n)]
    cum = [float(i) for i in range(n)]
    return Route(coords=coords, cum_miles=cum, cum_hours=[m / mph for m in cum], id="A")


class CheckpointTests(SimpleTestCase):
    def test_spacing_and_destination(self):
        cps = build_checkpoints(straight_route(60), 25, DEPART)
        self.assertEqual([c.mile for c in cps], [0, 25, 50, 60])

    def test_eta_uses_travel_time(self):
        cps = build_checkpoints(straight_route(100, mph=50), 50, DEPART)
        self.assertEqual(cps[1].eta, datetime(2026, 12, 15, 9, tzinfo=timezone.utc))
        self.assertEqual(cps[2].eta, datetime(2026, 12, 15, 10, tzinfo=timezone.utc))

    def test_covered_miles_add_up_to_route_length(self):
        for interval in (10, 25, 50):
            cps = build_checkpoints(straight_route(137), interval, DEPART)
            self.assertAlmostEqual(sum(c.covers_miles for c in cps), 137)

    def test_last_checkpoint_merges_with_destination(self):
        cps = build_checkpoints(straight_route(50), 25, DEPART)
        self.assertEqual([c.mile for c in cps], [0, 25, 50])


def route(rid, hours, no_travel=0, severe=0, high=0, avg=0.0):
    return {
        "id": rid,
        "duration_hours": hours,
        "summary": {"miles_by_level": {"no_travel": no_travel, "severe": severe, "high": high}, "avg_risk": avg},
    }


class RecommendationTests(SimpleTestCase):
    def test_fewest_severe_miles_beats_speed(self):
        best, reason = recommend([route("A", 10, severe=30), route("B", 12, severe=0, high=50)])
        self.assertEqual(best, "B")
        self.assertIn("fewer Severe miles", reason)

    def test_high_miles_break_severe_ties(self):
        best, _ = recommend([route("A", 10, high=40), route("B", 11, high=5)])
        self.assertEqual(best, "B")

    def test_average_risk_then_time(self):
        self.assertEqual(recommend([route("A", 10, avg=0.8), route("B", 11, avg=0.2)])[0], "B")
        self.assertEqual(recommend([route("A", 10), route("B", 9)])[0], "B")

    def test_no_travel_miles_rank_worst(self):
        best, _ = recommend([route("A", 10, no_travel=5), route("B", 14, severe=40)])
        self.assertEqual(best, "B")

    def test_ranks_are_assigned(self):
        routes = [route("A", 10, severe=5), route("B", 11), route("C", 12, high=3)]
        recommend(routes)
        self.assertEqual({r["id"]: r["rank"] for r in routes}, {"B": 1, "C": 2, "A": 3})

    def test_reason_explains_trade_off_against_fastest_route(self):
        _, reason = recommend([route("A", 10, severe=10), route("B", 11), route("C", 12, severe=10)])
        self.assertIn("than Route A", reason)
        self.assertIn("1h 0m of extra driving", reason)
