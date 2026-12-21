import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from env_monitor import aggregation, aqi, ingestion  # noqa: E402
from env_monitor.models import Reading, Sensor  # noqa: E402
from env_monitor.sensors import (  # noqa: E402
    SensorRegistry, apply_calibration, calibration_due, fit_calibration)


def make_registry():
    registry = SensorRegistry()
    registry.add(Sensor(id="s-pm25", station_id="st-1", metric="pm25"))
    registry.add(Sensor(id="s-temp", station_id="st-1", metric="temperature_c",
                        calibration_offset=1.0))
    registry.add(Sensor(id="s-old", station_id="st-1", metric="pm10",
                        status="retired"))
    return registry


class TestIngestion(unittest.TestCase):
    def setUp(self):
        self.registry = make_registry()

    def test_ingest_dicts_applies_calibration(self):
        result = ingestion.ingest_dicts(
            [{"sensor_id": "s-temp", "timestamp": "2026-12-20T00:00:00Z",
              "value": 20.0}], self.registry)
        self.assertEqual(result.accepted_count, 1)
        self.assertEqual(result.accepted[0].value, 21.0)
        self.assertEqual(result.accepted[0].raw_value, 20.0)

    def test_bad_rows_collected_not_fatal(self):
        result = ingestion.ingest_dicts([
            {"sensor_id": "ghost", "timestamp": "2026-12-20T00:00:00Z", "value": 1},
            {"sensor_id": "s-pm25", "timestamp": "bad", "value": 1},
            {"sensor_id": "s-pm25", "timestamp": "2026-12-20T00:00:00Z", "value": 99999},
            {"sensor_id": "s-old", "timestamp": "2026-12-20T00:00:00Z", "value": 1},
            {"sensor_id": "s-pm25", "timestamp": "2026-12-20T00:00:00Z", "value": 12},
        ], self.registry)
        self.assertEqual(result.accepted_count, 1)
        self.assertEqual(result.error_count, 4)

    def test_deduplication(self):
        row = {"sensor_id": "s-pm25", "timestamp": "2026-12-20T00:00:00Z",
               "value": 12}
        result = ingestion.ingest_dicts([row, dict(row)], self.registry)
        self.assertEqual((result.accepted_count, result.duplicates), (1, 1))
        again = ingestion.ingest_dicts(
            [row], self.registry,
            existing_keys={result.accepted[0].key})
        self.assertEqual(again.duplicates, 1)

    def test_fail_fast(self):
        with self.assertRaises(ValueError):
            ingestion.ingest_dicts(
                [{"sensor_id": "ghost", "timestamp": "2026-12-20T00:00:00Z",
                  "value": 1}], self.registry, fail_fast=True)

    def test_csv_ingestion_and_header_check(self):
        text = ("sensor_id,timestamp,value\n"
                "s-pm25,2026-12-20T00:00:00Z,18\n"
                "s-pm25,2026-12-20T01:00:00Z,22\n")
        result = ingestion.ingest_csv(text, self.registry)
        self.assertEqual(result.accepted_count, 2)
        with self.assertRaises(ValueError):
            ingestion.parse_csv("a,b\n1,2\n")

    def test_json_lines_ingestion(self):
        text = ('{"sensor_id":"s-pm25","timestamp":"2026-12-20T00:00:00Z",'
                '"value":18}\n\n')
        self.assertEqual(
            ingestion.ingest_json_lines(text, self.registry).accepted_count, 1)
        with self.assertRaises(ValueError):
            ingestion.parse_json_lines("{not json}")


class TestSensors(unittest.TestCase):
    def test_registry_queries(self):
        registry = make_registry()
        self.assertEqual(len(registry), 3)
        self.assertIn("s-pm25", registry)
        self.assertEqual(len(registry.active()), 2)
        self.assertEqual([s.id for s in registry.for_metric("pm25")], ["s-pm25"])
        with self.assertRaises(ValueError):
            registry.add(Sensor(id="s-pm25", station_id="st-1", metric="pm25"))
        with self.assertRaises(KeyError):
            registry.get("ghost")

    def test_fit_calibration(self):
        scale, offset = fit_calibration([0, 10, 20], [1, 21, 41])
        self.assertAlmostEqual(scale, 2.0)
        self.assertAlmostEqual(offset, 1.0)
        with self.assertRaises(ValueError):
            fit_calibration([5, 5], [1, 2])

    def test_apply_calibration_and_due(self):
        sensor = Sensor(id="s", station_id="st", metric="pm25")
        apply_calibration(sensor, [0, 10], [0, 20], calibrated_on="2026-01-01")
        self.assertEqual(sensor.calibrate(5), 10.0)
        from datetime import date
        self.assertTrue(calibration_due(sensor, 180, today=date(2026, 12, 20)))
        self.assertFalse(calibration_due(sensor, 180, today=date(2026, 2, 1)))
        never = Sensor(id="x", station_id="st", metric="pm25")
        self.assertTrue(calibration_due(never))


class TestAggregation(unittest.TestCase):
    def test_describe(self):
        stats = aggregation.describe([1, 2, 3, 4])
        self.assertEqual(stats["count"], 4)
        self.assertAlmostEqual(stats["mean"], 2.5)
        self.assertAlmostEqual(stats["median"], 2.5)
        self.assertEqual((stats["min"], stats["max"], stats["sum"]), (1, 4, 10))
        self.assertEqual(aggregation.describe([])["count"], 0)

    def test_percentile_and_stddev(self):
        self.assertAlmostEqual(aggregation.percentile([0, 100], 95), 95.0)
        self.assertAlmostEqual(aggregation.stddev([2, 2, 2]), 0.0)
        with self.assertRaises(ValueError):
            aggregation.percentile([], 50)

    def test_bucketize_by_hour_and_day(self):
        readings = [
            Reading("s", "2026-12-20T00:15:00Z", 10),
            Reading("s", "2026-12-20T00:45:00Z", 20),
            Reading("s", "2026-12-20T01:05:00Z", 30),
        ]
        hourly = aggregation.bucketize(readings, "hour")
        self.assertEqual(sorted(hourly), ["2026-12-20T00:00", "2026-12-20T01:00"])
        self.assertAlmostEqual(hourly["2026-12-20T00:00"]["mean"], 15.0)
        daily = aggregation.bucketize(readings, "day")
        self.assertEqual(daily["2026-12-20"]["count"], 3)
        with self.assertRaises(ValueError):
            aggregation.bucketize(readings, "week")

    def test_rolling_mean_and_latest(self):
        self.assertEqual(aggregation.rolling_mean([1, 2, 3], 2), [1.0, 1.5, 2.5])
        readings = [Reading("s", "2026-12-20T00:00:00Z", 1),
                    Reading("s", "2026-12-20T02:00:00Z", 3),
                    Reading("t", "2026-12-20T01:00:00Z", 2)]
        latest = aggregation.latest_per_sensor(readings)
        self.assertEqual(latest["s"].value, 3.0)
        self.assertEqual(latest["t"].value, 2.0)

    def test_filter_window(self):
        from datetime import datetime, timezone
        readings = [Reading("s", f"2026-12-20T0{h}:00:00Z", h) for h in range(5)]
        window = aggregation.filter_window(
            readings,
            start=datetime(2026, 12, 20, 1, tzinfo=timezone.utc),
            end=datetime(2026, 12, 20, 3, tzinfo=timezone.utc))
        self.assertEqual([r.value for r in window], [1.0, 2.0, 3.0])


class TestAqi(unittest.TestCase):
    def test_pm25_breakpoints(self):
        self.assertEqual(aqi.pm25_aqi(0), 0)
        self.assertEqual(aqi.pm25_aqi(12.0), 50)
        self.assertEqual(aqi.pm25_aqi(35.4), 100)
        self.assertEqual(aqi.pm25_aqi(55.4), 150)
        self.assertEqual(aqi.pm25_aqi(999), 500)

    def test_pm10_breakpoints(self):
        self.assertEqual(aqi.pm10_aqi(54), 50)
        self.assertEqual(aqi.pm10_aqi(154), 100)
        with self.assertRaises(ValueError):
            aqi.pm10_aqi(-1)

    def test_overall_and_category(self):
        result = aqi.overall_aqi(pm25=35.4, pm10=54)
        self.assertEqual(result["aqi"], 100)
        self.assertEqual(result["dominant"], "pm25")
        self.assertEqual(result["category"], "Moderate")
        self.assertEqual(aqi.category_for(30)["category"], "Good")
        self.assertEqual(aqi.category_for(450)["category"], "Hazardous")
        with self.assertRaises(ValueError):
            aqi.overall_aqi()


if __name__ == "__main__":
    unittest.main()
