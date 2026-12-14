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


MET_DOC = {"properties": {"timeseries": [
    {"time": "2026-12-15T08:00:00Z", "data": {"instant": {"details": {"wind_speed": 10.0, "air_temperature": 3.0}},
                                              "next_1_hours": {"details": {"precipitation_amount": 2.54}}}},
    {"time": "2026-12-15T09:00:00Z", "data": {"instant": {"details": {"wind_speed": 5.0, "air_temperature": -2.0}},
                                              "next_6_hours": {"details": {"precipitation_amount": 6.0}}}},
]}}


class FallbackTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch.object(weather, "get_json", return_value=MET_DOC)
    def test_met_norway_parsing(self, _):
        row = weather._fetch_met_point((350, -970), datetime(2026, 12, 15, 8, tzinfo=timezone.utc), 10)
        self.assertAlmostEqual(row[0].wind_mph, 22.37, places=1)
        self.assertAlmostEqual(row[0].rain_in_hr, 0.1)
        self.assertEqual(row[1].rain_in_hr, 0.0)  # below freezing: counted as snow
        self.assertAlmostEqual(row[1].snow_in_hr, 0.7 / 2.54)
        self.assertTrue(row[6].available)
        self.assertFalse(row[7].available)  # past the last 6-hour block

    @mock.patch.object(weather, "_fetch_met_batch", side_effect=fake_fetch)
    @mock.patch.object(weather, "_fetch_batch", side_effect=weather.RateLimited("limited"))
    def test_falls_back_when_open_meteo_is_rate_limited(self, primary, fallback):
        f = get_forecast([(35.0, -97.0)], START, hours_needed=10)
        self.assertTrue(f.at(0, START).available)
        get_forecast([(40.0, -90.0)], START, hours_needed=10)
        self.assertEqual(primary.call_count, 1)  # remembers the limit instead of asking again
        self.assertEqual(fallback.call_count, 2)
