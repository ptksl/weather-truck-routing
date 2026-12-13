from datetime import datetime, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from routing.services import weather
from routing.services.weather import Reading, get_forecast

START = datetime(2026, 12, 15, 8, 20, tzinfo=timezone.utc)


def fake_fetch(cells, start, hours):
    return [[Reading(float(h), 0.0, 0.0) for h in range(hours)] for _ in cells]


class ForecastTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch.object(weather, "_fetch_batch", side_effect=fake_fetch)
    def test_nearby_points_share_one_lookup_and_cache_is_reused(self, fetch):
        points = [(35.01, -97.01), (35.02, -97.03), (36.0, -98.0)]  # first two fall in the same 0.1 degree cell
        f = get_forecast(points, START, hours_needed=10)
        self.assertEqual(len(fetch.call_args.args[0]), 2)
        self.assertEqual(len(f.series), 3)
        get_forecast(points[:2], START, hours_needed=30)  # same window (rounded up), all cached
        self.assertEqual(fetch.call_count, 1)

    @mock.patch.object(weather, "_fetch_batch", side_effect=fake_fetch)
    def test_reading_at_nearest_hour(self, _):
        f = get_forecast([(35.0, -97.0)], START, hours_needed=10)  # window starts 08:00
        self.assertEqual(f.at(0, datetime(2026, 12, 15, 10, 40, tzinfo=timezone.utc)).wind_mph, 3.0)
        self.assertFalse(f.at(0, datetime(2026, 12, 30, tzinfo=timezone.utc)).available)
