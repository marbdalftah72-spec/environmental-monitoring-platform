"""Threshold alerting: rules, evaluation, cooldown and lifecycle."""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, Iterable, List, Optional

from .config import PlatformConfig
from .models import Alert, Reading, Sensor, parse_timestamp, utcnow_iso
from .validation import validate_metric


@dataclass
class ThresholdRule:
    metric: str
    warning: Optional[float] = None
    critical: Optional[float] = None
    direction: str = "above"  # above | below
    cooldown_minutes: int = 60

    def __post_init__(self) -> None:
        validate_metric(self.metric)
        if self.direction not in ("above", "below"):
            raise ValueError("direction must be 'above' or 'below'")
        if self.warning is None and self.critical is None:
            raise ValueError("rule needs a warning and/or critical threshold")
        if (self.warning is not None and self.critical is not None
                and self.direction == "above" and self.warning > self.critical):
            raise ValueError("warning must be <= critical for 'above' rules")
        if (self.warning is not None and self.critical is not None
                and self.direction == "below" and self.warning < self.critical):
            raise ValueError("warning must be >= critical for 'below' rules")

    def evaluate(self, value: float) -> Optional[tuple]:
        """Return (severity, threshold) if breached, else None."""
        if self.direction == "above":
            if self.critical is not None and value >= self.critical:
                return ("critical", self.critical)
            if self.warning is not None and value >= self.warning:
                return ("warning", self.warning)
        else:
            if self.critical is not None and value <= self.critical:
                return ("critical", self.critical)
            if self.warning is not None and value <= self.warning:
                return ("warning", self.warning)
        return None


def rules_from_config(config: PlatformConfig) -> List[ThresholdRule]:
    rules = []
    for metric, levels in sorted(config.thresholds.items()):
        rules.append(ThresholdRule(
            metric=metric, warning=levels.get("warning"),
            critical=levels.get("critical"),
            cooldown_minutes=config.default_alert_cooldown_minutes))
    # Low dissolved oxygen / extreme pH are 'below'/'above' special cases.
    rules.append(ThresholdRule(metric="dissolved_oxygen_mgl",
                               warning=5.0, critical=3.0, direction="below",
                               cooldown_minutes=config.default_alert_cooldown_minutes))
    return rules


class AlertManager:
    def __init__(self, rules: Iterable[ThresholdRule] = (),
                 alerts: Iterable[Alert] = ()) -> None:
        self.rules: Dict[str, ThresholdRule] = {r.metric: r for r in rules}
        self.alerts: List[Alert] = list(alerts)
        self._counter = itertools.count(1)
        for alert in self.alerts:  # keep ids unique after reload
            suffix = alert.id.rsplit("-", 1)[-1]
            if suffix.isdigit():
                self._counter = itertools.count(
                    max(int(suffix) + 1, 1))

    def add_rule(self, rule: ThresholdRule) -> ThresholdRule:
        self.rules[rule.metric] = rule
        return rule

    def _in_cooldown(self, sensor_id: str, severity: str,
                     moment_iso: str, cooldown_minutes: int) -> bool:
        if cooldown_minutes <= 0:
            return False
        moment = parse_timestamp(moment_iso)
        for alert in reversed(self.alerts):
            if alert.sensor_id != sensor_id or alert.severity != severity:
                continue
            if alert.status == "resolved":
                continue
            raised = parse_timestamp(alert.created_at)
            if moment - raised < timedelta(minutes=cooldown_minutes):
                return True
            return False
        return False

    def evaluate_reading(self, reading: Reading, sensor: Sensor) -> Optional[Alert]:
        rule = self.rules.get(sensor.metric)
        if rule is None:
            return None
        hit = rule.evaluate(reading.value)
        if hit is None:
            return None
        severity, threshold = hit
        if self._in_cooldown(sensor.id, severity, reading.timestamp,
                             rule.cooldown_minutes):
            return None
        alert = Alert(
            id=f"alert-{next(self._counter)}",
            station_id=sensor.station_id, sensor_id=sensor.id,
            metric=sensor.metric, severity=severity,
            message=(f"{sensor.metric}={reading.value:g} {sensor.unit} "
                     f"{'at or above' if rule.direction == 'above' else 'at or below'} "
                     f"{severity} threshold {threshold:g}"),
            value=reading.value, threshold=float(threshold),
            created_at=reading.timestamp)
        self.alerts.append(alert)
        return alert

    def evaluate_many(self, pairs: Iterable[tuple]) -> List[Alert]:
        raised = []
        for reading, sensor in pairs:
            alert = self.evaluate_reading(reading, sensor)
            if alert is not None:
                raised.append(alert)
        return raised

    def open_alerts(self) -> List[Alert]:
        return [a for a in self.alerts if a.status != "resolved"]

    def by_severity(self, severity: str) -> List[Alert]:
        return [a for a in self.alerts if a.severity == severity]

    def get(self, alert_id: str) -> Alert:
        for alert in self.alerts:
            if alert.id == alert_id:
                return alert
        raise KeyError(f"unknown alert {alert_id!r}")

    def acknowledge(self, alert_id: str, by: str = "operator") -> Alert:
        alert = self.get(alert_id)
        alert.acknowledge(by)
        return alert

    def resolve(self, alert_id: str, at: Optional[str] = None) -> Alert:
        alert = self.get(alert_id)
        alert.resolve(at or utcnow_iso())
        return alert

    def counts(self) -> Dict[str, int]:
        result = {"total": len(self.alerts), "open": 0,
                  "acknowledged": 0, "resolved": 0,
                  "warning": 0, "critical": 0, "info": 0}
        for alert in self.alerts:
            result[alert.status] = result.get(alert.status, 0) + 1
            result[alert.severity] = result.get(alert.severity, 0) + 1
        return result
