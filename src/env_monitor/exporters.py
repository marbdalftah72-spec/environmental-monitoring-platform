"""Exporters: readings/alerts to CSV and JSON, stations to GeoJSON."""
from __future__ import annotations

import csv
import io
import json
from typing import Iterable, List

from .models import Alert, Reading, Sensor, Station


def readings_to_csv(readings: Iterable[Reading]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["sensor_id", "timestamp", "value", "raw_value", "quality"])
    for r in sorted(readings, key=lambda x: (x.sensor_id, x.timestamp)):
        writer.writerow([r.sensor_id, r.timestamp, r.value, r.raw_value, r.quality])
    return buffer.getvalue()


def alerts_to_csv(alerts: Iterable[Alert]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "station_id", "sensor_id", "metric", "severity",
                     "status", "value", "threshold", "created_at", "message"])
    for a in alerts:
        writer.writerow([a.id, a.station_id, a.sensor_id, a.metric, a.severity,
                         a.status, a.value, a.threshold, a.created_at, a.message])
    return buffer.getvalue()


def to_json(payload, indent: int = 2) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=indent,
                      sort_keys=True) + "\n"


def readings_to_json_lines(readings: Iterable[Reading]) -> str:
    lines = [json.dumps(r.to_dict(), ensure_ascii=False, sort_keys=True)
             for r in sorted(readings, key=lambda x: (x.sensor_id, x.timestamp))]
    return "\n".join(lines) + ("\n" if lines else "")


def stations_to_geojson(stations: Iterable[Station],
                        sensors: Iterable[Sensor] = ()) -> dict:
    sensor_counts: dict = {}
    for sensor in sensors:
        sensor_counts[sensor.station_id] = sensor_counts.get(sensor.station_id, 0) + 1
    features: List[dict] = []
    for station in stations:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point",
                         "coordinates": [station.longitude, station.latitude]},
            "properties": {
                "id": station.id, "name": station.name, "kind": station.kind,
                "elevation_m": station.elevation_m,
                "sensor_count": sensor_counts.get(station.id, 0),
            },
        })
    return {"type": "FeatureCollection", "features": features}
