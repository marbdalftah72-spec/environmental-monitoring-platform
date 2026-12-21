import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from env_monitor import geo, units, validation  # noqa: E402
from env_monitor.models import Alert, Reading, Sensor, Station, parse_timestamp  # noqa: E402


class TestModels(unittest.TestCase):
    def test_station_round_trip(self):
        s = Station(id="st-1", name="Riverside", latitude=30.0, longitude=31.0)
        self.assertEqual(Station.from_dict(s.to_dict()), s)

    def test_sensor_default_unit_and_calibration(self):
        s = Sensor(id="s-1", station_id="st-1", metric="pm25",
                   calibration_offset=2.0, calibration_scale=1.5)
        self.assertEqual(s.unit, "ug/m3")
        self.assertEqual(s.calibrate(10.0), 17.0)

    def test_reading_normalises_z_timestamp(self):
        r = Reading(sensor_id="s-1", timestamp="2026-12-20T10:00:00Z", value=5)
        self.assertEqual(r.timestamp, "2026-12-20T10:00:00+00:00")
        self.assertEqual(r.raw_value, 5.0)
        self.assertEqual(r.key, ("s-1", r.timestamp))

    def test_parse_timestamp_naive_is_utc(self):
        dt = parse_timestamp("2026-12-20T10:00:00")
        self.assertEqual(dt.utcoffset().total_seconds(), 0)

    def test_parse_timestamp_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_timestamp("not-a-date")

    def test_alert_lifecycle(self):
        a = Alert(id="alert-1", station_id="st", sensor_id="s", metric="pm25",
                  severity="warning", message="m", value=40, threshold=35.4)
        a.acknowledge("ops")
        self.assertEqual(a.status, "acknowledged")
        a.resolve("2026-12-20T12:00:00+00:00")
        self.assertEqual(a.status, "resolved")
        with self.assertRaises(ValueError):
            a.acknowledge()


class TestValidation(unittest.TestCase):
    def test_validate_id(self):
        self.assertEqual(validation.validate_id(" st-1 "), "st-1")
        for bad in ("", "-x", "has space", "x" * 65, None):
            with self.assertRaises(ValueError):
                validation.validate_id(bad)

    def test_lat_lon_ranges(self):
        self.assertEqual(validation.validate_latitude(90), 90.0)
        with self.assertRaises(ValueError):
            validation.validate_latitude(90.1)
        with self.assertRaises(ValueError):
            validation.validate_longitude(-181)

    def test_metric_and_value_range(self):
        self.assertEqual(validation.validate_value("humidity_pct", 50), 50.0)
        with self.assertRaises(ValueError):
            validation.validate_value("humidity_pct", 101)
        with self.assertRaises(ValueError):
            validation.validate_value("nope", 1)
        # Non-strict mode allows out-of-range but still finite numbers.
        self.assertEqual(
            validation.validate_value("humidity_pct", 101, strict_range=False),
            101.0)
        with self.assertRaises(ValueError):
            validation.validate_value("pm25", float("nan"))

    def test_station_dict_validation(self):
        clean = validation.validate_station_dict(
            {"id": "a", "name": "A", "latitude": "1", "longitude": 2})
        self.assertEqual(clean["kind"], "multi")
        with self.assertRaises(ValueError):
            validation.validate_station_dict(
                {"id": "a", "name": "A", "latitude": 0, "longitude": 0,
                 "kind": "space"})

    def test_sensor_dict_zero_scale_rejected(self):
        with self.assertRaises(ValueError):
            validation.validate_sensor_dict(
                {"id": "s", "station_id": "st", "metric": "pm25",
                 "calibration_scale": 0})

    def test_collect_errors(self):
        errors = validation.collect_errors([
            lambda: validation.validate_latitude(999),
            lambda: validation.validate_id("ok"),
            lambda: validation.validate_metric("bogus"),
        ])
        self.assertEqual(len(errors), 2)


class TestUnits(unittest.TestCase):
    def test_temperature(self):
        self.assertAlmostEqual(units.convert(100, "celsius", "fahrenheit"), 212)
        self.assertAlmostEqual(units.convert(32, "f", "c"), 0)
        self.assertAlmostEqual(units.convert(0, "celsius", "kelvin"), 273.15)
        self.assertAlmostEqual(units.convert(273.15, "k", "fahrenheit"), 32)

    def test_pressure_wind_concentration(self):
        self.assertAlmostEqual(units.convert(1013.25, "hpa", "atm"), 1.0)
        self.assertAlmostEqual(units.convert(10, "m/s", "km/h"), 36.0)
        self.assertAlmostEqual(units.convert(1000, "ppb", "ppm"), 1.0)
        self.assertAlmostEqual(units.convert(1, "mg/m3", "ug/m3"), 1000.0)
        self.assertAlmostEqual(units.convert(1, "in", "mm"), 25.4)

    def test_same_unit_and_bad_conversion(self):
        self.assertEqual(units.convert(5, "ppm", "ppm"), 5.0)
        with self.assertRaises(ValueError):
            units.convert(5, "ppm", "celsius")

    def test_dew_point_and_heat_index(self):
        self.assertAlmostEqual(units.dew_point_c(20, 100), 20.0, places=1)
        self.assertGreater(units.heat_index_c(35, 80), 35)
        with self.assertRaises(ValueError):
            units.dew_point_c(20, 0)

    def test_wind_chill_colder_than_air(self):
        self.assertLess(units.wind_chill_c(0, 10), 0)


class TestGeo(unittest.TestCase):
    def setUp(self):
        self.a = Station(id="a", name="A", latitude=30.0444, longitude=31.2357)
        self.b = Station(id="b", name="B", latitude=31.2001, longitude=29.9187)

    def test_haversine_known_distance(self):
        # Cairo -> Alexandria is roughly 180 km.
        d = geo.haversine_km(30.0444, 31.2357, 31.2001, 29.9187)
        self.assertTrue(170 < d < 195)
        self.assertEqual(geo.haversine_km(0, 0, 0, 0), 0.0)

    def test_bearing_north(self):
        self.assertAlmostEqual(geo.bearing_deg(0, 0, 1, 0), 0.0, places=5)
        self.assertAlmostEqual(geo.bearing_deg(0, 0, 0, 1), 90.0, places=5)

    def test_bounding_box_contains_point(self):
        box = geo.bounding_box(30.0, 31.0, 50)
        self.assertLess(box[0], 30.0)
        self.assertGreater(box[2], 30.0)
        self.assertLess(box[1], 31.0)
        self.assertGreater(box[3], 31.0)

    def test_nearest_and_within(self):
        nearest, dist = geo.nearest_station([self.a, self.b], 30.05, 31.24)
        self.assertEqual(nearest.id, "a")
        self.assertLess(dist, 2)
        within = geo.stations_within([self.a, self.b], 30.05, 31.24, 10)
        self.assertEqual([s.id for s in within], ["a"])
        self.assertIsNone(geo.nearest_station([], 0, 0))

    def test_centroid(self):
        lat, lon = geo.centroid([self.a, self.b])
        self.assertAlmostEqual(lat, (30.0444 + 31.2001) / 2)
        self.assertIsNone(geo.centroid([]))


if __name__ == "__main__":
    unittest.main()
