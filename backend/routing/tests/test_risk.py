from django.test import SimpleTestCase

from routing.services.risk import Risk, assess, rain_level, risk_score, snow_level, wind_level


class ThresholdTests(SimpleTestCase):
    def test_wind_bands(self):
        cases = [(0, Risk.LOW), (24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE), (35, Risk.HIGH),
                 (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE), (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL)]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(wind_level(mph), expected)

    def test_rain_bands(self):
        cases = [(0.09, Risk.LOW), (0.10, Risk.MODERATE), (0.25, Risk.HIGH), (0.50, Risk.SEVERE),
                 (1.00, Risk.SEVERE), (1.01, Risk.NO_TRAVEL)]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(rain_level(inches), expected)

    def test_snow_bands(self):
        cases = [(0.4, Risk.LOW), (0.5, Risk.MODERATE), (1.0, Risk.HIGH), (2.0, Risk.SEVERE),
                 (3.0, Risk.SEVERE), (3.1, Risk.NO_TRAVEL)]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(snow_level(inches), expected)


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(assess(55, 0, 0, load_lb=0).level, Risk.NO_TRAVEL)

    def test_45_mph_heavy_load_is_no_travel(self):
        self.assertEqual(assess(46, 0, 0, load_lb=30_001).level, Risk.NO_TRAVEL)
        self.assertEqual(assess(46, 0, 0, load_lb=30_000).level, Risk.SEVERE)

    def test_35_mph_very_heavy_load_is_severe(self):
        a = assess(36, 0, 0, load_lb=40_001)
        self.assertEqual(a.level, Risk.SEVERE)
        self.assertIn("load", a.reasons)
        self.assertEqual(assess(36, 0, 0, load_lb=40_000).level, Risk.HIGH)

    def test_worst_condition_wins(self):
        a = assess(10, 0.6, 0.2, load_lb=20_000)
        self.assertEqual(a.level, Risk.SEVERE)
        self.assertEqual(a.reasons, ("rain",))


class ScoreTests(SimpleTestCase):
    def test_score_is_never_below_level(self):
        for wind in range(0, 70, 3):
            for load in (10_000, 35_000, 45_000):
                level = assess(wind, 0, 0, load).level
                self.assertGreaterEqual(risk_score(wind, 0, 0, load), float(level))

    def test_score_interpolates_within_band(self):
        self.assertAlmostEqual(risk_score(30, 0, 0, 0), 1.5)
        self.assertEqual(risk_score(0, 0, 0, 0), 0.0)
        self.assertEqual(risk_score(60, 0, 0, 0), 4.0)
