"""Ingestion of readings from dicts, CSV text and JSON-lines text.

Every row is validated against its sensor (metric range, calibration).
Bad rows are collected as errors instead of aborting the whole batch,
unless ``fail_fast`` is requested.
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from typing import Dict, Iterable, List

from .models import Reading
from .sensors import SensorRegistry
from .validation import validate_timestamp, validate_value, validate_quality


@dataclass
class IngestResult:
    accepted: List[Reading] = field(default_factory=list)
    errors: List[dict] = field(default_factory=list)
    duplicates: int = 0

    @property
    def accepted_count(self) -> int:
        return len(self.accepted)

    @property
    def error_count(self) -> int:
        return len(self.errors)

    def summary(self) -> dict:
        return {"accepted": self.accepted_count, "errors": self.error_count,
                "duplicates": self.duplicates}


def _row_to_reading(row: dict, registry: SensorRegistry,
                    strict_range: bool) -> Reading:
    sensor_id = str(row.get("sensor_id", "")).strip()
    sensor = registry.find(sensor_id)
    if sensor is None:
        raise ValueError(f"unknown sensor_id {sensor_id!r}")
    if sensor.status == "retired":
        raise ValueError(f"sensor {sensor_id!r} is retired")
    timestamp = validate_timestamp(row.get("timestamp"))
    if "value" not in row or str(row.get("value")).strip() == "":
        raise ValueError("missing value")
    raw = float(row["value"])  # may raise ValueError with a clear message
    calibrated = sensor.calibrate(raw)
    value = validate_value(sensor.metric, calibrated, strict_range=strict_range)
    quality = validate_quality(row.get("quality", "good") or "good")
    return Reading(sensor_id=sensor_id, timestamp=timestamp, value=value,
                   raw_value=raw, quality=quality)


def ingest_dicts(rows: Iterable[dict], registry: SensorRegistry,
                 existing_keys: set | None = None,
                 strict_range: bool = True,
                 deduplicate: bool = True,
                 fail_fast: bool = False) -> IngestResult:
    result = IngestResult()
    seen = set(existing_keys or set())
    for index, row in enumerate(rows):
        try:
            reading = _row_to_reading(dict(row), registry, strict_range)
        except (ValueError, TypeError, KeyError) as exc:
            if fail_fast:
                raise
            result.errors.append({"row": index, "error": str(exc),
                                  "data": {k: str(v) for k, v in dict(row).items()}})
            continue
        if deduplicate and reading.key in seen:
            result.duplicates += 1
            continue
        seen.add(reading.key)
        result.accepted.append(reading)
    result.accepted.sort(key=lambda r: (r.sensor_id, r.timestamp))
    return result


def parse_csv(text: str) -> List[dict]:
    """Parse CSV with a header row; requires sensor_id,timestamp,value."""
    reader = csv.DictReader(io.StringIO(text.strip()))
    if reader.fieldnames is None:
        raise ValueError("CSV input is empty")
    headers = [h.strip() for h in reader.fieldnames]
    missing = {"sensor_id", "timestamp", "value"} - set(headers)
    if missing:
        raise ValueError(f"CSV missing required columns: {sorted(missing)}")
    rows = []
    for raw_row in reader:
        if not raw_row or all(not (v or "").strip() for v in raw_row.values()):
            continue
        rows.append({k.strip(): (v.strip() if isinstance(v, str) else v)
                     for k, v in raw_row.items() if k})
    return rows


def parse_json_lines(text: str) -> List[dict]:
    rows = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON on line {line_no}: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"line {line_no} is not a JSON object")
        rows.append(obj)
    return rows


def ingest_csv(text: str, registry: SensorRegistry, **kwargs) -> IngestResult:
    return ingest_dicts(parse_csv(text), registry, **kwargs)


def ingest_json_lines(text: str, registry: SensorRegistry, **kwargs) -> IngestResult:
    return ingest_dicts(parse_json_lines(text), registry, **kwargs)
