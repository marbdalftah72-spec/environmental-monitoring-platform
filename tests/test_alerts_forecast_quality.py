import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from env_monitor import forecasting, quality  # noqa: E402
from env_monitor.alerts import AlertManager, ThresholdRule, rules_from_config  # noqa: E402
from env_monitor.config import PlatformConfig  # noqa: E402
from env_monitor.models import Reading, Sensor  # noqa: E402


def pm_sensor():
    return Sensor(id="s-pm25", station_id="st-1", metric="pm25")


class TestAlerts(unittest.TestCase):
    def test_rule_evaluate_above(self):
        rule = ThresholdRule(metric="pm25", warning=35.4, critical=150.4)
        self.assertIsNone(rule.evaluate(10))
        self.assertEqual(rule.evaluate(40), ("warning", 35.4))
        self.assertEqual(rule.evaluate(200), ("critical", 150.4))

    def test_rule_evaluate_below(self):
        rule = ThresholdRule(metric="dissolved_oxygen_mgl", warning=5,
                             critical=3, direction="below")
        self.assertEqual(rule.evaluate(4), ("warning", 5))
        self.assertEqual(rule.evaluate(2), ("critical", 3))
        self.assertIsNone(rule.evaluate(8))

    def test_rule_validation(self):
        with self.assertRaises(ValueError):
            ThresholdRule(metric="pm25")  # no thresholds
        with self.assertRaises(ValueError):
            ThresholdRule(metric="pm25", warning=200, critical=100)
        with self.assertRaises(ValueError):
            ThresholdRule(metric="bogus", warning=1)

    def test_manager_raises_and_cooldown_suppresses(self):
        manager = AlertManager([ThresholdRule(
            metric="pm25", warning=35.4, critical=150.4, cooldown_minutes=60)])
        sensor = pm_sensor()
        first = manager.evaluate_reading(
            Reading("s-pm25", "2026-12-20T00:00:00Z", 50), sensor)
        self.assertIsNotNone(first)
        self.assertEqual(first.severity, "warning")
        suppressed = manager.evaluate_reading(
            Reading("s-pm25", "2026-12-20T00:30:00Z", 55), sensor)
        self.assertIsNone(suppressed)
        later = manager.evaluate_reading(
            Reading("s-pm25", "2026-12-20T02:00:00Z", 55), sensor)
        self.assertIsNotNone(later)
        self.assertNotEqual(first.id, later.id)

    def test_manager_lifecycle_and_counts(self):
        manager = AlertManager(rules_from_config(PlatformConfig()))
        sensor = pm_sensor()
        alert = manager.evaluate_reading(
            Reading("s-pm25", "2026-12-20T00:00:00Z", 500), sensor)
        self.assertEqual(alert.severity, "critical")
        manager.acknowledge(alert.id, by="ops")
        self.assertEqual(manager.counts()["acknowledged"], 1)
        manager.resolve(alert.id)
        self.assertEqual(manager.open_alerts(), [])
        with self.assertRaises(KeyError):
            manager.get("alert-999")

    def test_no_rule_no_alert(self):
        manager = AlertManager([])
        self.assertIsNone(manager.evaluate_reading(
            Reading("s-pm25", "2026-12-20T00:00:00Z", 500), pm_sensor()))


class TestForecasting(unittest.TestCase):
    def test_moving_average(self):
        self.assertEqual(
            forecasting.moving_average_forecast([1, 2, 3, 4], window=2, horizon=2),
            [3.5, 3.5])
        with self.assertRaises(ValueError):
            forecasting.moving_average_forecast([])

    def test_exponential_smoothing(self):
        smoothed = forecasting.exponential_smoothing([10, 20], alpha=0.5)
        self.assertEqual(smoothed, [10.0, 15.0])
        self.assertEqual(
            forecasting.exponential_forecast([10, 20], alpha=0.5, horizon=2),
            [15.0, 15.0])
        with self.assertRaises(ValueError):
            forecasting.exponential_smoothing([1], alpha=0)

    def test_linear_trend_and_forecast(self):
        trend = forecasting.linear_trend([1, 3, 5, 7])
        self.assertAlmostEqual(trend["slope"], 2.0)
        self.assertAlmostEqual(trend["intercept"], 1.0)
        self.assertAlmostEqual(trend["r_squared"], 1.0)
        self.assertEqual(forecasting.linear_forecast([1, 3, 5, 7], 2), [9.0, 11.0])

    def test_forecast_summary_shape(self):
        summary = forecasting.forecast_summary([10, 12, 14, 16], horizon=3)
        self.assertEqual(summary["points"], 4)
        self.assertEqual(len(summary["linear"]), 3)
        self.assertLess(summary["band_low"][0], summary["linear"][0])
        self.assertGreater(summary["band_high"][0], summary["linear"][0])

    def test_error_metrics(self):
        self.assertAlmostEqual(
            forecasting.mean_absolute_error([1, 2], [1, 4]), 1.0)
        self.assertAlmostEqual(
            forecasting.root_mean_square_error([1, 2], [1, 4]), 2 ** 0.5)
        with self.assertRaises(ValueError):
            forecasting.mean_absolute_error([1], [1, 2])


def hourly(values, sensor="s"):
    return [Reading(sensor, f"2026-12-20T{h:02d}:00:00Z", v)
            for h, v in enumerate(values)]


class TestQuality(unittest.TestCase):
    def test_completeness_full_and_partial(self):
        full = quality.completeness(hourly([1, 2, 3]), 60)
        self.assertEqual(full["ratio"], 1.0)
        sparse = [Reading("s", "2026-12-20T00:00:00Z", 1),
                  Reading("s", "2026-12-20T04:00:00Z", 2)]
        partial = quality.completeness(sparse, 60)
        self.assertEqual(partial["expected"], 5)
        self.assertAlmostEqual(partial["ratio"], 0.4)

    def test_find_gaps(self):
        readings = [Reading("s", "2026-12-20T00:00:00Z", 1),
                    Reading("s", "2026-12-20T01:00:00Z", 2),
                    Reading("s", "2026-12-20T05:00:00Z", 3)]
        gaps = quality.find_gaps(readings, max_gap_minutes=120)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["gap_minutes"], 240.0)

    def test_detect_outliers(self):
        readings = hourly([10, 11, 9, 10, 11, 10, 9, 10, 11, 10, 500])
        outliers = quality.detect_outliers(readings, z_threshold=2.5)
        self.assertEqual([r.value for r in outliers], [500.0])
        self.assertEqual(quality.detect_outliers(hourly([1, 100])), [])

    def test_detect_stuck(self):
        readings = hourly([7.1, 7.1, 7.1, 7.1, 7.1, 7.2, 7.3])
        runs = quality.detect_stuck(readings, min_run=5)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["length"], 5)
        self.assertEqual(quality.detect_stuck(hourly([1, 2, 3])), [])

    def test_health_score_and_breakdown(self):
        readings = hourly([10, 11, 12, 13])
        health = quality.sensor_health(readings)
        self.assertEqual(health["health_score"], 100.0)
        self.assertEqual(health["quality"]["good"], 4)
        empty = quality.sensor_health([])
        self.assertEqual(empty["readings"], 0)

    def test_prune_older_than(self):
        readings = [Reading("s", "2025-01-01T00:00:00Z", 1),
                    Reading("s", "2026-12-20T00:00:00Z", 2)]
        kept = quality.prune_older_than(
            readings, days=30,
            now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertEqual([r.value for r in kept], [2.0])


if __name__ == "__main__":
    unittest.main()
