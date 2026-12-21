"""API-like interface: the ``Platform`` facade and a stdlib WSGI app.

``Platform`` wires every subsystem together (registry, ingestion, alerts,
storage, reporting, forecasting, quality, export). The WSGI application
exposes the same operations as JSON-over-HTTP routes and can be served with
``wsgiref.simple_server`` or any WSGI container.
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional
from urllib.parse import parse_qs

from . import exporters, forecasting, geo, quality, reporting
from .aggregation import bucketize, describe_readings
from .alerts import AlertManager, ThresholdRule, rules_from_config
from .aqi import overall_aqi
from .config import PlatformConfig
from .events import EventBus
from .ingestion import IngestResult, ingest_csv, ingest_dicts, ingest_json_lines
from .models import Alert, Reading, Sensor, Station
from .sensors import SensorRegistry
from .storage import JsonFileStore, MemoryStore
from .validation import validate_sensor_dict, validate_station_dict


class Platform:
    """Facade over all subsystems, optionally persisted to a JSON file."""

    def __init__(self, db_path: Optional[str] = None,
                 config: Optional[PlatformConfig] = None,
                 store=None) -> None:
        self.config = (config or PlatformConfig()).validate()
        self.store = store or (JsonFileStore(db_path) if db_path else MemoryStore())
        self.events = EventBus()
        state = self.store.load()
        self.stations: Dict[str, Station] = {}
        for raw in state["stations"]:
            station = Station.from_dict(validate_station_dict(raw))
            self.stations[station.id] = station
        self.registry = SensorRegistry(
            Sensor.from_dict(validate_sensor_dict(raw))
            for raw in state["sensors"])
        self.readings: List[Reading] = [Reading.from_dict(r)
                                        for r in state["readings"]]
        self.alert_manager = AlertManager(
            rules_from_config(self.config),
            [Alert.from_dict(a) for a in state["alerts"]])

    # -- persistence -----------------------------------------------------
    def _persist(self) -> None:
        self.store.save({
            "stations": [s.to_dict() for s in self.list_stations()],
            "sensors": [s.to_dict() for s in self.registry.all()],
            "readings": [r.to_dict() for r in self.readings],
            "alerts": [a.to_dict() for a in self.alert_manager.alerts],
        })

    # -- stations & sensors ----------------------------------------------
    def add_station(self, station: Station) -> Station:
        station = Station.from_dict(validate_station_dict(station.to_dict()))
        if station.id in self.stations:
            raise ValueError(f"duplicate station id {station.id!r}")
        self.stations[station.id] = station
        self.events.publish("station.added", {"station_id": station.id})
        self._persist()
        return station

    def get_station(self, station_id: str) -> Station:
        try:
            return self.stations[station_id]
        except KeyError:
            raise KeyError(f"unknown station {station_id!r}") from None

    def list_stations(self) -> List[Station]:
        return [self.stations[k] for k in sorted(self.stations)]

    def remove_station(self, station_id: str) -> bool:
        if station_id not in self.stations:
            return False
        del self.stations[station_id]
        for sensor in self.registry.for_station(station_id):
            self.registry.remove(sensor.id)
        self.events.publish("station.removed", {"station_id": station_id})
        self._persist()
        return True

    def add_sensor(self, sensor: Sensor) -> Sensor:
        sensor = Sensor.from_dict(validate_sensor_dict(sensor.to_dict()))
        if sensor.station_id not in self.stations:
            raise ValueError(
                f"sensor references unknown station {sensor.station_id!r}")
        self.registry.add(sensor)
        self.events.publish("sensor.added", {"sensor_id": sensor.id})
        self._persist()
        return sensor

    def list_sensors(self, station_id: Optional[str] = None) -> List[Sensor]:
        if station_id:
            return self.registry.for_station(station_id)
        return self.registry.all()

    def nearest_station(self, latitude: float, longitude: float):
        return geo.nearest_station(self.list_stations(), latitude, longitude)

    # -- ingestion ---------------------------------------------------------
    def _absorb(self, result: IngestResult) -> IngestResult:
        self.readings.extend(result.accepted)
        self.readings.sort(key=lambda r: (r.sensor_id, r.timestamp))
        raised = self.alert_manager.evaluate_many(
            (reading, self.registry.get(reading.sensor_id))
            for reading in result.accepted)
        for alert in raised:
            self.events.publish("alert.raised", alert.to_dict())
        if result.accepted:
            self.events.publish("readings.ingested", result.summary())
        self._persist()
        return result

    def _ingest_kwargs(self) -> dict:
        return {
            "existing_keys": {r.key for r in self.readings},
            "strict_range": self.config.strict_range_validation,
            "deduplicate": self.config.deduplicate_readings,
        }

    def ingest_dicts(self, rows: Iterable[dict]) -> IngestResult:
        return self._absorb(ingest_dicts(rows, self.registry,
                                         **self._ingest_kwargs()))

    def ingest_csv(self, text: str) -> IngestResult:
        return self._absorb(ingest_csv(text, self.registry,
                                       **self._ingest_kwargs()))

    def ingest_json_lines(self, text: str) -> IngestResult:
        return self._absorb(ingest_json_lines(text, self.registry,
                                              **self._ingest_kwargs()))

    # -- queries -----------------------------------------------------------
    def readings_for(self, sensor_id: Optional[str] = None,
                     metric: Optional[str] = None) -> List[Reading]:
        out = list(self.readings)
        if sensor_id:
            out = [r for r in out if r.sensor_id == sensor_id]
        if metric:
            ids = {s.id for s in self.registry.for_metric(metric)}
            out = [r for r in out if r.sensor_id in ids]
        return out

    def describe(self, sensor_id: str) -> dict:
        return describe_readings(self.readings_for(sensor_id=sensor_id))

    def buckets(self, sensor_id: str, granularity: str = "hour") -> dict:
        return bucketize(self.readings_for(sensor_id=sensor_id), granularity)

    def forecast(self, sensor_id: str, horizon: int = 3) -> dict:
        values = [r.value for r in self.readings_for(sensor_id=sensor_id)]
        return forecasting.forecast_summary(values, horizon=horizon)

    def sensor_health(self, sensor_id: str) -> dict:
        return quality.sensor_health(self.readings_for(sensor_id=sensor_id))

    def station_aqi(self, station_id: str) -> Optional[dict]:
        station = self.get_station(station_id)
        summary = reporting.station_summary(
            station, self.registry.for_station(station_id), self.readings)
        return summary["aqi"]  # type: ignore[return-value]

    @staticmethod
    def aqi(pm25: Optional[float] = None, pm10: Optional[float] = None) -> dict:
        return overall_aqi(pm25=pm25, pm10=pm10)

    # -- alerts --------------------------------------------------------------
    def add_rule(self, rule: ThresholdRule) -> ThresholdRule:
        return self.alert_manager.add_rule(rule)

    def list_alerts(self, status: Optional[str] = None) -> List[Alert]:
        alerts = self.alert_manager.alerts
        if status:
            alerts = [a for a in alerts if a.status == status]
        return list(alerts)

    def acknowledge_alert(self, alert_id: str, by: str = "operator") -> Alert:
        alert = self.alert_manager.acknowledge(alert_id, by)
        self._persist()
        return alert

    def resolve_alert(self, alert_id: str) -> Alert:
        alert = self.alert_manager.resolve(alert_id)
        self.events.publish("alert.resolved", {"alert_id": alert_id})
        self._persist()
        return alert

    # -- reporting / export ----------------------------------------------------
    def summary(self) -> dict:
        return reporting.platform_summary(
            self.list_stations(), self.registry.all(),
            self.readings, self.alert_manager.alerts)

    def markdown_report(self) -> str:
        return reporting.markdown_report(
            self.config.report_title, self.list_stations(),
            self.registry.all(), self.readings, self.alert_manager.alerts)

    def export_csv(self) -> str:
        return exporters.readings_to_csv(self.readings)

    def export_geojson(self) -> dict:
        return exporters.stations_to_geojson(self.list_stations(),
                                             self.registry.all())

    def prune(self, retention_days: Optional[int] = None) -> int:
        days = retention_days or self.config.retention_days
        before = len(self.readings)
        self.readings = quality.prune_older_than(self.readings, days)
        removed = before - len(self.readings)
        if removed:
            self._persist()
        return removed


def seed_demo(platform: Platform) -> Platform:
    """Populate a platform with a small deterministic demonstration set."""
    platform.add_station(Station(id="st-river", name="Riverside",
                                 latitude=30.0444, longitude=31.2357,
                                 kind="multi", elevation_m=23))
    platform.add_station(Station(id="st-hill", name="Hilltop",
                                 latitude=30.15, longitude=31.35,
                                 kind="air", elevation_m=180))
    platform.add_sensor(Sensor(id="s-pm25", station_id="st-river", metric="pm25"))
    platform.add_sensor(Sensor(id="s-temp", station_id="st-river",
                               metric="temperature_c"))
    platform.add_sensor(Sensor(id="s-ph", station_id="st-river", metric="ph"))
    platform.add_sensor(Sensor(id="s-pm10", station_id="st-hill", metric="pm10"))
    rows = []
    pm25_series = [18.0, 22.5, 31.0, 44.0, 58.0, 41.0, 36.0, 29.0]
    for hour, value in enumerate(pm25_series):
        rows.append({"sensor_id": "s-pm25",
                     "timestamp": f"2026-12-20T{hour:02d}:00:00+00:00",
                     "value": value})
        rows.append({"sensor_id": "s-temp",
                     "timestamp": f"2026-12-20T{hour:02d}:00:00+00:00",
                     "value": 19.0 + hour * 0.8})
        rows.append({"sensor_id": "s-ph",
                     "timestamp": f"2026-12-20T{hour:02d}:00:00+00:00",
                     "value": 7.1})
        rows.append({"sensor_id": "s-pm10",
                     "timestamp": f"2026-12-20T{hour:02d}:00:00+00:00",
                     "value": 60.0 + hour * 4})
    platform.ingest_dicts(rows)
    return platform


# -- WSGI JSON application ---------------------------------------------------

def _json_response(start_response, status: str, payload) -> List[bytes]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    start_response(status, [("Content-Type", "application/json"),
                            ("Content-Length", str(len(body)))])
    return [body]


def make_wsgi_app(platform: Platform):
    """Return a WSGI callable exposing JSON routes over ``platform``."""

    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/") or "/"
        query = {k: v[0] for k, v in
                 parse_qs(environ.get("QUERY_STRING", "")).items()}
        try:
            if path == "/health" and method == "GET":
                return _json_response(start_response, "200 OK",
                                      {"status": "ok",
                                       "service": platform.config.name})
            if path == "/summary" and method == "GET":
                return _json_response(start_response, "200 OK",
                                      platform.summary())
            if path == "/stations" and method == "GET":
                return _json_response(
                    start_response, "200 OK",
                    [s.to_dict() for s in platform.list_stations()])
            if path == "/stations" and method == "POST":
                data = _read_json_body(environ)
                station = platform.add_station(Station.from_dict(data))
                return _json_response(start_response, "201 Created",
                                      station.to_dict())
            if path == "/sensors" and method == "GET":
                return _json_response(
                    start_response, "200 OK",
                    [s.to_dict() for s in
                     platform.list_sensors(query.get("station_id"))])
            if path == "/sensors" and method == "POST":
                data = _read_json_body(environ)
                sensor = platform.add_sensor(Sensor.from_dict(data))
                return _json_response(start_response, "201 Created",
                                      sensor.to_dict())
            if path == "/readings" and method == "GET":
                readings = platform.readings_for(
                    sensor_id=query.get("sensor_id"),
                    metric=query.get("metric"))
                return _json_response(start_response, "200 OK",
                                      [r.to_dict() for r in readings])
            if path == "/readings" and method == "POST":
                data = _read_json_body(environ)
                rows = data if isinstance(data, list) else [data]
                result = platform.ingest_dicts(rows)
                return _json_response(start_response, "200 OK",
                                      result.summary() | {
                                          "errors_detail": result.errors})
            if path == "/alerts" and method == "GET":
                return _json_response(
                    start_response, "200 OK",
                    [a.to_dict() for a in
                     platform.list_alerts(query.get("status"))])
            if path == "/report" and method == "GET":
                body = platform.markdown_report().encode("utf-8")
                start_response("200 OK", [
                    ("Content-Type", "text/markdown; charset=utf-8"),
                    ("Content-Length", str(len(body)))])
                return [body]
            if path == "/geojson" and method == "GET":
                return _json_response(start_response, "200 OK",
                                      platform.export_geojson())
            return _json_response(start_response, "404 Not Found",
                                  {"error": f"no route {method} {path}"})
        except (ValueError, KeyError) as exc:
            return _json_response(start_response, "400 Bad Request",
                                  {"error": str(exc)})

    return app


def _read_json_body(environ) -> object:
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    raw = environ["wsgi.input"].read(length) if length else b""
    if not raw:
        raise ValueError("request body must be JSON")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON body: {exc}") from exc
