"""Input validation shared by every subsystem.

All validators raise ``ValueError`` with a human-readable message and return
the cleaned value on success, so callers can use them inline.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, List

from .models import METRICS, STATION_KINDS, SENSOR_STATUSES, parse_timestamp

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")


def validate_id(value: Any, field_name: str = "id") -> str:
    if not isinstance(value, str) or not _ID_RE.match(value.strip()):
        raise ValueError(
            f"{field_name} must be 1-64 chars of letters/digits/_/./- "
            f"starting alphanumeric, got {value!r}")
    return value.strip()


def validate_name(value: Any, field_name: str = "name") -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    if len(value.strip()) > 200:
        raise ValueError(f"{field_name} must be at most 200 characters")
    return value.strip()


def validate_latitude(value: Any) -> float:
    lat = _as_finite_float(value, "latitude")
    if not -90.0 <= lat <= 90.0:
        raise ValueError(f"latitude out of range [-90, 90]: {lat}")
    return lat


def validate_longitude(value: Any) -> float:
    lon = _as_finite_float(value, "longitude")
    if not -180.0 <= lon <= 180.0:
        raise ValueError(f"longitude out of range [-180, 180]: {lon}")
    return lon


def validate_metric(value: Any) -> str:
    if value not in METRICS:
        known = ", ".join(sorted(METRICS))
        raise ValueError(f"unknown metric {value!r}; known metrics: {known}")
    return str(value)


def validate_station_kind(value: Any) -> str:
    if value not in STATION_KINDS:
        raise ValueError(f"station kind must be one of {STATION_KINDS}, got {value!r}")
    return str(value)


def validate_sensor_status(value: Any) -> str:
    if value not in SENSOR_STATUSES:
        raise ValueError(f"sensor status must be one of {SENSOR_STATUSES}, got {value!r}")
    return str(value)


def _as_finite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field_name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be finite, got {value!r}")
    return number


def validate_value(metric: str, value: Any, strict_range: bool = True) -> float:
    """Validate a reading value against the metric's plausible range."""
    validate_metric(metric)
    number = _as_finite_float(value, "value")
    if strict_range:
        spec = METRICS[metric]
        if not spec["min"] <= number <= spec["max"]:
            raise ValueError(
                f"value {number} outside plausible range for {metric} "
                f"[{spec['min']}, {spec['max']}] {spec['unit']}")
    return number


def validate_timestamp(value: Any) -> str:
    return parse_timestamp(str(value)).isoformat()


def validate_quality(value: Any) -> str:
    if value not in ("good", "suspect", "bad"):
        raise ValueError(f"quality must be good|suspect|bad, got {value!r}")
    return str(value)


def validate_station_dict(data: dict) -> dict:
    return {
        "id": validate_id(data.get("id")),
        "name": validate_name(data.get("name")),
        "latitude": validate_latitude(data.get("latitude")),
        "longitude": validate_longitude(data.get("longitude")),
        "kind": validate_station_kind(data.get("kind", "multi")),
        "elevation_m": _as_finite_float(data.get("elevation_m", 0.0), "elevation_m"),
        "installed_on": str(data.get("installed_on", "")),
        "notes": str(data.get("notes", "")),
    }


def validate_sensor_dict(data: dict) -> dict:
    metric = validate_metric(data.get("metric"))
    scale = _as_finite_float(data.get("calibration_scale", 1.0), "calibration_scale")
    if scale == 0:
        raise ValueError("calibration_scale must not be zero")
    return {
        "id": validate_id(data.get("id")),
        "station_id": validate_id(data.get("station_id"), "station_id"),
        "metric": metric,
        "unit": str(data.get("unit") or METRICS[metric]["unit"]),
        "status": validate_sensor_status(data.get("status", "active")),
        "calibration_offset": _as_finite_float(
            data.get("calibration_offset", 0.0), "calibration_offset"),
        "calibration_scale": scale,
        "installed_on": str(data.get("installed_on", "")),
        "last_calibrated_on": str(data.get("last_calibrated_on", "")),
    }


def collect_errors(checks: Iterable) -> List[str]:
    """Run zero-arg validator callables, returning all error messages."""
    errors: List[str] = []
    for check in checks:
        try:
            check()
        except ValueError as exc:
            errors.append(str(exc))
    return errors
