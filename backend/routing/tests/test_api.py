from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from routing.services.geocoding import GeocodeError
from routing.services.http import UpstreamError


def payload(**overrides):
    body = {
        "origin": "Chicago, IL",
        "destination": "Denver, CO",
        "departure": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_lb": 35000,
        "interval_miles": 25,
    }
    body.update(overrides)
    return body


class PlanApiTests(SimpleTestCase):
    def post(self, url="/api/plan", **overrides):
        return self.client.post(url, payload(**overrides), content_type="application/json")

    @mock.patch("routing.services.planner.plan_trip", return_value={"routes": []})
    def test_valid_request_calls_planner(self, plan_trip):
        resp = self.post()
        self.assertEqual(resp.status_code, 200)
        trip = plan_trip.call_args.args[0]
        self.assertEqual((trip.origin, trip.load_lb, trip.interval_miles), ("Chicago, IL", 35000, 25))

    def test_rejects_bad_interval_and_past_departure(self):
        self.assertEqual(self.post(interval_miles=30).status_code, 400)
        self.assertEqual(self.post(departure=(timezone.now() - timedelta(days=1)).isoformat()).status_code, 400)
        self.assertEqual(self.post(departure=(timezone.now() + timedelta(days=30)).isoformat()).status_code, 400)

    def test_rejects_negative_load(self):
        self.assertEqual(self.post(load_lb=-1).status_code, 400)

    @mock.patch("routing.services.planner.plan_trip", side_effect=GeocodeError("Could not find 'Nowhere'"))
    def test_unknown_place_is_422(self, _):
        resp = self.post()
        self.assertEqual(resp.status_code, 422)
        self.assertIn("Nowhere", resp.json()["detail"])

    @mock.patch("routing.services.planner.heatmap", side_effect=UpstreamError("api.open-meteo.com returned HTTP 503"))
    def test_upstream_outage_is_502(self, _):
        self.assertEqual(self.post("/api/heatmap").status_code, 502)
