import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from env_monitor import Platform, Sensor, Station, make_wsgi_app, seed_demo  # noqa: E402
from env_monitor.cli import main as cli_main  # noqa: E402
from env_monitor.config import PlatformConfig  # noqa: E402
from env_monitor.events import EventBus  # noqa: E402
from env_monitor.storage import JsonFileStore, MemoryStore  # noqa: E402


def small_platform():
    platform = Platform()
    platform.add_station(Station(id="st-1", name="Riverside",
                                 latitude=30.0444, longitude=31.2357))
    platform.add_sensor(Sensor(id="s-pm25", station_id="st-1", metric="pm25"))
    return platform


class TestPlatform(unittest.TestCase):
    def test_add_station_sensor_and_duplicates(self):
        platform = small_platform()
        with self.assertRaises(ValueError):
            platform.add_station(Station(id="st-1", name="Dup",
                                         latitude=0, longitude=0))
        with self.assertRaises(ValueError):
            platform.add_sensor(Sensor(id="x", station_id="ghost", metric="pm25"))
        self.assertEqual(len(platform.list_stations()), 1)
        self.assertEqual(len(platform.list_sensors("st-1")), 1)

    def test_ingest_raises_alert_and_summary(self):
        platform = small_platform()
        result = platform.ingest_dicts([
            {"sensor_id": "s-pm25", "timestamp": "2026-12-20T00:00:00Z",
             "value": 200}])
        self.assertEqual(result.accepted_count, 1)
        alerts = platform.list_alerts()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].severity, "critical")
        summary = platform.summary()
        self.assertEqual(summary["readings"], 1)
        self.assertEqual(summary["alerts"]["critical"], 1)

    def test_alert_ack_resolve_via_platform(self):
        platform = small_platform()
        platform.ingest_dicts([{"sensor_id": "s-pm25",
                                "timestamp": "2026-12-20T00:00:00Z",
                                "value": 200}])
        alert_id = platform.list_alerts()[0].id
        platform.acknowledge_alert(alert_id, by="ops")
        self.assertEqual(platform.list_alerts("acknowledged")[0].id, alert_id)
        platform.resolve_alert(alert_id)
        self.assertEqual(platform.list_alerts("open"), [])

    def test_csv_and_json_lines_ingest(self):
        platform = small_platform()
        platform.ingest_csv("sensor_id,timestamp,value\n"
                            "s-pm25,2026-12-20T00:00:00Z,10\n")
        platform.ingest_json_lines(
            '{"sensor_id":"s-pm25","timestamp":"2026-12-20T01:00:00Z",'
            '"value":12}\n')
        self.assertEqual(len(platform.readings_for(metric="pm25")), 2)
        self.assertAlmostEqual(platform.describe("s-pm25")["mean"], 11.0)

    def test_report_geojson_export(self):
        platform = seed_demo(Platform())
        report = platform.markdown_report()
        self.assertIn("# Environmental Monitoring Report", report)
        self.assertIn("Riverside", report)
        self.assertIn("AQI", report)
        geojson = platform.export_geojson()
        self.assertEqual(geojson["type"], "FeatureCollection")
        self.assertEqual(len(geojson["features"]), 2)
        csv_text = platform.export_csv()
        self.assertTrue(csv_text.startswith("sensor_id,timestamp,value"))

    def test_station_aqi_and_forecast_and_health(self):
        platform = seed_demo(Platform())
        aqi = platform.station_aqi("st-river")
        self.assertIsNotNone(aqi)
        self.assertIn("category", aqi)
        forecast = platform.forecast("s-pm25", horizon=2)
        self.assertEqual(len(forecast["linear"]), 2)
        health = platform.sensor_health("s-pm25")
        self.assertEqual(health["readings"], 8)

    def test_nearest_station_and_remove(self):
        platform = seed_demo(Platform())
        nearest, _ = platform.nearest_station(30.05, 31.24)
        self.assertEqual(nearest.id, "st-river")
        self.assertTrue(platform.remove_station("st-hill"))
        self.assertFalse(platform.remove_station("st-hill"))
        self.assertEqual(platform.list_sensors("st-hill"), [])

    def test_persistence_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "nested", "data.json")
            platform = Platform(db_path=db)
            platform.add_station(Station(id="st-1", name="Riverside",
                                         latitude=30, longitude=31))
            platform.add_sensor(Sensor(id="s-pm25", station_id="st-1",
                                       metric="pm25"))
            platform.ingest_dicts([{"sensor_id": "s-pm25",
                                    "timestamp": "2026-12-20T00:00:00Z",
                                    "value": 200}])
            reloaded = Platform(db_path=db)
            self.assertEqual(reloaded.summary()["stations"], 1)
            self.assertEqual(reloaded.summary()["readings"], 1)
            self.assertEqual(len(reloaded.list_alerts()), 1)
            # Alert ids keep increasing after reload (no collision).
            reloaded.ingest_dicts([{"sensor_id": "s-pm25",
                                    "timestamp": "2026-12-21T00:00:00Z",
                                    "value": 200}])
            ids = [a.id for a in reloaded.list_alerts()]
            self.assertEqual(len(ids), len(set(ids)))

    def test_events_published(self):
        platform = Platform()
        seen = []
        platform.events.subscribe("*", lambda e: seen.append(e["type"]))
        platform.add_station(Station(id="st-1", name="R", latitude=0, longitude=0))
        platform.add_sensor(Sensor(id="s", station_id="st-1", metric="pm25"))
        platform.ingest_dicts([{"sensor_id": "s",
                                "timestamp": "2026-12-20T00:00:00Z",
                                "value": 200}])
        self.assertIn("station.added", seen)
        self.assertIn("alert.raised", seen)
        self.assertIn("readings.ingested", seen)


class TestStorageConfigEvents(unittest.TestCase):
    def test_memory_store_isolation(self):
        store = MemoryStore()
        state = store.load()
        state["stations"].append({"id": "x"})
        self.assertEqual(store.load()["stations"], [])

    def test_json_store_atomic_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "db.json")
            store = JsonFileStore(path)
            self.assertEqual(store.load()["stations"], [])
            store.save({"stations": [{"id": "a"}], "sensors": [],
                        "readings": [], "alerts": []})
            self.assertEqual(store.load()["stations"][0]["id"], "a")
            self.assertEqual(os.listdir(tmp), ["db.json"])  # no temp leftovers

    def test_config_validation_and_env(self):
        config = PlatformConfig.from_dict({"retention_days": 30,
                                           "unknown_key": 1})
        self.assertEqual(config.retention_days, 30)
        with self.assertRaises(ValueError):
            PlatformConfig(thresholds={"pm25": {"warning": 200,
                                                "critical": 100}}).validate()
        with self.assertRaises(ValueError):
            PlatformConfig(thresholds={"bogus": {"warning": 1}}).validate()
        os.environ["ENV_MONITOR_RETENTION_DAYS"] = "90"
        try:
            self.assertEqual(PlatformConfig.from_env().retention_days, 90)
        finally:
            del os.environ["ENV_MONITOR_RETENTION_DAYS"]

    def test_event_bus_isolates_bad_subscribers(self):
        bus = EventBus()
        received = []
        bus.subscribe("x", lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
        bus.subscribe("x", lambda e: received.append(e))
        bus.publish("x", {"n": 1})
        self.assertEqual(len(received), 1)
        self.assertEqual(len(bus.errors), 1)
        self.assertEqual(len(bus.history("x")), 1)


def call_wsgi(app, method, path, body=None, query=""):
    payload = json.dumps(body).encode() if body is not None else b""
    environ = {
        "REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(payload)), "wsgi.input": io.BytesIO(payload),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    chunks = app(environ, start_response)
    return captured["status"], b"".join(chunks).decode()


class TestWsgiApi(unittest.TestCase):
    def setUp(self):
        self.platform = seed_demo(Platform())
        self.app = make_wsgi_app(self.platform)

    def test_health_and_summary(self):
        status, body = call_wsgi(self.app, "GET", "/health")
        self.assertEqual(status, "200 OK")
        self.assertEqual(json.loads(body)["status"], "ok")
        status, body = call_wsgi(self.app, "GET", "/summary")
        self.assertEqual(json.loads(body)["stations"], 2)

    def test_create_station_and_sensor(self):
        status, _ = call_wsgi(self.app, "POST", "/stations", {
            "id": "st-new", "name": "New", "latitude": 1, "longitude": 2})
        self.assertEqual(status, "201 Created")
        status, body = call_wsgi(self.app, "POST", "/sensors", {
            "id": "s-new", "station_id": "st-new", "metric": "co2_ppm"})
        self.assertEqual(status, "201 Created")
        self.assertEqual(json.loads(body)["unit"], "ppm")

    def test_post_readings_and_list_alerts(self):
        status, body = call_wsgi(self.app, "POST", "/readings", [
            {"sensor_id": "s-pm25", "timestamp": "2026-12-21T00:00:00Z",
             "value": 300}])
        self.assertEqual(json.loads(body)["accepted"], 1)
        status, body = call_wsgi(self.app, "GET", "/alerts", query="status=open")
        self.assertTrue(any(a["severity"] == "critical"
                            for a in json.loads(body)))

    def test_report_geojson_and_404_and_400(self):
        status, body = call_wsgi(self.app, "GET", "/report")
        self.assertIn("Riverside", body)
        status, body = call_wsgi(self.app, "GET", "/geojson")
        self.assertEqual(json.loads(body)["type"], "FeatureCollection")
        status, _ = call_wsgi(self.app, "GET", "/nope")
        self.assertEqual(status, "404 Not Found")
        status, body = call_wsgi(self.app, "POST", "/stations", {
            "id": "bad id!", "name": "X", "latitude": 0, "longitude": 0})
        self.assertEqual(status, "400 Bad Request")
        self.assertIn("error", json.loads(body))


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli_main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_demo_command(self):
        code, out, _ = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Riverside", out)

    def test_aqi_and_convert_commands(self):
        code, out, _ = self.run_cli(["aqi", "--pm25", "35.4"])
        self.assertEqual(json.loads(out)["aqi"], 100)
        code, out, _ = self.run_cli(
            ["convert", "--value", "25", "--from", "celsius",
             "--to", "fahrenheit"])
        self.assertIn("77", out)
        code, _, err = self.run_cli(["aqi"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_db_workflow_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "data.json")
            csv_path = os.path.join(tmp, "readings.csv")
            with open(csv_path, "w", encoding="utf-8") as handle:
                handle.write("sensor_id,timestamp,value\n"
                             "s-pm25,2026-12-20T00:00:00Z,10\n"
                             "s-pm25,2026-12-20T01:00:00Z,14\n")
            self.assertEqual(self.run_cli(
                ["add-station", "--db", db, "--id", "st-1", "--name", "R",
                 "--latitude", "30", "--longitude", "31"])[0], 0)
            self.assertEqual(self.run_cli(
                ["add-sensor", "--db", db, "--id", "s-pm25",
                 "--station-id", "st-1", "--metric", "pm25"])[0], 0)
            code, out, _ = self.run_cli(
                ["ingest", "--db", db, "--csv", csv_path])
            self.assertEqual((code, json.loads(out)["accepted"]), (0, 2))
            code, out, _ = self.run_cli(["summary", "--db", db])
            self.assertEqual(json.loads(out)["readings"], 2)
            code, out, _ = self.run_cli(["report", "--db", db])
            self.assertIn("## R (st-1)", out)
            code, out, _ = self.run_cli(["export", "--db", db])
            self.assertIn("s-pm25", out)
            code, out, _ = self.run_cli(
                ["forecast", "--db", db, "--sensor-id", "s-pm25"])
            self.assertEqual(code, 0)
            self.assertIn("linear", json.loads(out))


if __name__ == "__main__":
    unittest.main()
