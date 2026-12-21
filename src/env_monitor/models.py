"""Domain models for the Environmental Monitoring Platform.

Entities are plain dataclasses with ``to_dict`` / ``from_dict`` round-trips so
they can be persisted as JSON without any third-party serializer.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# metric name -> (canonical unit, plausible minimum, plausible maximum, label)
METRICS: Dict[str, Dict[str, Any]] = {
    "temperature_c": {"unit": "degC", "min": -60.0, "max": 60.0, "label": "Air temperature"},
    "humidity_pct": {"unit": "%RH", "min": 0.0, "max": 100.0, "label": "Relative humidity"},
    "pressure_hpa": {"unit": "hPa", "min": 800.0, "max": 1100.0, "label": "Barometric pressure"},
    "pm25": {"unit": "ug/m3", "min": 0.0, "max": 1000.0, "label": "PM2.5 particulate"},
    "pm10": {"unit": "ug/m3", "min": 0.0, "max": 1500.0, "label": "PM10 particulate"},
    "co2_ppm": {"unit": "ppm", "min": 300.0, "max": 10000.0, "label": "Carbon dioxide"},
    "co_ppm": {"unit": "ppm", "min": 0.0, "max": 500.0, "label": "Carbon monoxide"},
    "no2_ppb": {"unit": "ppb", "min": 0.0, "max": 2000.0, "label": "Nitrogen dioxide"},
    "o3_ppb": {"unit": "ppb", "min": 0.0, "max": 1000.0, "label": "Ozone"},
    "wind_speed_ms": {"unit": "m/s", "min": 0.0, "max": 80.0, "label": "Wind speed"},
    "rainfall_mm": {"unit": "mm", "min": 0.0, "max": 500.0, "label": "Rainfall"},
    "ph": {"unit": "pH", "min": 0.0, "max": 14.0, "label": "Water pH"},
    "dissolved_oxygen_mgl": {"unit": "mg/L", "min": 0.0, "max": 20.0, "label": "Dissolved oxygen"},
    "turbidity_ntu": {"unit": "NTU", "min": 0.0, "max": 4000.0, "label": "Water turbidity"},
    "noise_db": {"unit": "dB", "min": 0.0, "max": 140.0, "label": "Noise level"},
    "uv_index": {"unit": "UVI", "min": 0.0, "max": 20.0, "label": "UV index"},
}

STATION_KINDS = ("air", "water", "weather", "noise", "multi")
SENSOR_STATUSES = ("active", "maintenance", "offline", "retired")
ALERT_SEVERITIES = ("info", "warning", "critical")
ALERT_STATUSES = ("open", "acknowledged", "resolved")


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_timestamp(text: str) -> datetime:
    """Parse an ISO-8601 timestamp; a trailing ``Z`` means UTC."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    cleaned = text.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"invalid ISO-8601 timestamp: {text!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class Station:
    id: str
    name: str
    latitude: float
    longitude: float
    kind: str = "multi"
    elevation_m: float = 0.0
    installed_on: str = ""
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Station":
        return cls(
            id=str(data["id"]), name=str(data["name"]),
            latitude=float(data["latitude"]), longitude=float(data["longitude"]),
            kind=str(data.get("kind", "multi")),
            elevation_m=float(data.get("elevation_m", 0.0)),
            installed_on=str(data.get("installed_on", "")),
            notes=str(data.get("notes", "")),
        )


@dataclass
class Sensor:
    id: str
    station_id: str
    metric: str
    unit: str = ""
    status: str = "active"
    calibration_offset: float = 0.0
    calibration_scale: float = 1.0
    installed_on: str = ""
    last_calibrated_on: str = ""

    def __post_init__(self) -> None:
        if not self.unit and self.metric in METRICS:
            self.unit = METRICS[self.metric]["unit"]

    def calibrate(self, raw_value: float) -> float:
        """Apply the linear calibration: ``value * scale + offset``."""
        return float(raw_value) * self.calibration_scale + self.calibration_offset

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Sensor":
        return cls(
            id=str(data["id"]), station_id=str(data["station_id"]),
            metric=str(data["metric"]), unit=str(data.get("unit", "")),
            status=str(data.get("status", "active")),
            calibration_offset=float(data.get("calibration_offset", 0.0)),
            calibration_scale=float(data.get("calibration_scale", 1.0)),
            installed_on=str(data.get("installed_on", "")),
            last_calibrated_on=str(data.get("last_calibrated_on", "")),
        )


@dataclass
class Reading:
    sensor_id: str
    timestamp: str
    value: float
    raw_value: Optional[float] = None
    quality: str = "good"  # good | suspect | bad

    def __post_init__(self) -> None:
        self.value = float(self.value)
        if self.raw_value is None:
            self.raw_value = self.value
        else:
            self.raw_value = float(self.raw_value)
        # Normalise the timestamp to canonical ISO form with offset.
        self.timestamp = parse_timestamp(self.timestamp).isoformat()

    @property
    def moment(self) -> datetime:
        return parse_timestamp(self.timestamp)

    @property
    def key(self) -> tuple:
        return (self.sensor_id, self.timestamp)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Reading":
        return cls(
            sensor_id=str(data["sensor_id"]),
            timestamp=str(data["timestamp"]),
            value=float(data["value"]),
            raw_value=data.get("raw_value"),
            quality=str(data.get("quality", "good")),
        )


@dataclass
class Alert:
    id: str
    station_id: str
    sensor_id: str
    metric: str
    severity: str
    message: str
    value: float
    threshold: float
    created_at: str = field(default_factory=utcnow_iso)
    status: str = "open"
    acknowledged_by: str = ""
    resolved_at: str = ""

    def acknowledge(self, by: str = "operator") -> None:
        if self.status == "resolved":
            raise ValueError("cannot acknowledge a resolved alert")
        self.status = "acknowledged"
        self.acknowledged_by = by

    def resolve(self, at: Optional[str] = None) -> None:
        self.status = "resolved"
        self.resolved_at = at or utcnow_iso()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Alert":
        return cls(
            id=str(data["id"]), station_id=str(data["station_id"]),
            sensor_id=str(data["sensor_id"]), metric=str(data["metric"]),
            severity=str(data["severity"]), message=str(data["message"]),
            value=float(data["value"]), threshold=float(data["threshold"]),
            created_at=str(data.get("created_at") or utcnow_iso()),
            status=str(data.get("status", "open")),
            acknowledged_by=str(data.get("acknowledged_by", "")),
            resolved_at=str(data.get("resolved_at", "")),
        )
