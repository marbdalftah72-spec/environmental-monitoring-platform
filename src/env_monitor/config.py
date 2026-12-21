"""Typed platform configuration (plain operational settings)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import Any, Dict

from .models import METRICS


@dataclass
class PlatformConfig:
    name: str = "Environmental Monitoring Platform"
    strict_range_validation: bool = True
    deduplicate_readings: bool = True
    default_alert_cooldown_minutes: int = 60
    retention_days: int = 365
    report_title: str = "Environmental Monitoring Report"
    # metric -> {"warning": x, "critical": y} high thresholds
    thresholds: Dict[str, Dict[str, float]] = field(default_factory=lambda: {
        "pm25": {"warning": 35.4, "critical": 150.4},
        "pm10": {"warning": 154.0, "critical": 354.0},
        "co2_ppm": {"warning": 1000.0, "critical": 2000.0},
        "co_ppm": {"warning": 9.0, "critical": 35.0},
        "temperature_c": {"warning": 38.0, "critical": 45.0},
        "noise_db": {"warning": 70.0, "critical": 90.0},
        "turbidity_ntu": {"warning": 5.0, "critical": 50.0},
    })

    def validate(self) -> "PlatformConfig":
        if not self.name.strip():
            raise ValueError("config name must be non-empty")
        if self.default_alert_cooldown_minutes < 0:
            raise ValueError("default_alert_cooldown_minutes must be >= 0")
        if self.retention_days <= 0:
            raise ValueError("retention_days must be > 0")
        for metric, levels in self.thresholds.items():
            if metric not in METRICS:
                raise ValueError(f"thresholds reference unknown metric {metric!r}")
            warning, critical = levels.get("warning"), levels.get("critical")
            if warning is not None and critical is not None and warning > critical:
                raise ValueError(
                    f"warning threshold exceeds critical for {metric}")
        return self

    def threshold_for(self, metric: str, severity: str):
        return self.thresholds.get(metric, {}).get(severity)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlatformConfig":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered).validate()

    @classmethod
    def from_json_file(cls, path: str) -> "PlatformConfig":
        with open(path, "r", encoding="utf-8") as handle:
            return cls.from_dict(json.load(handle))

    @classmethod
    def from_env(cls, prefix: str = "ENV_MONITOR_") -> "PlatformConfig":
        """Read a few non-sensitive overrides from the environment."""
        data: Dict[str, Any] = {}
        if os.environ.get(prefix + "NAME"):
            data["name"] = os.environ[prefix + "NAME"]
        if os.environ.get(prefix + "RETENTION_DAYS"):
            data["retention_days"] = int(os.environ[prefix + "RETENTION_DAYS"])
        if os.environ.get(prefix + "STRICT") is not None:
            data["strict_range_validation"] = os.environ[
                prefix + "STRICT"].lower() in ("1", "true", "yes")
        return cls.from_dict(data)
