"""Sensor registry helpers: lookup, calibration and drift estimation."""
from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional

from .models import Sensor


class SensorRegistry:
    def __init__(self, sensors: Iterable[Sensor] = ()) -> None:
        self._by_id: Dict[str, Sensor] = {}
        for sensor in sensors:
            self.add(sensor)

    def add(self, sensor: Sensor) -> Sensor:
        if sensor.id in self._by_id:
            raise ValueError(f"duplicate sensor id {sensor.id!r}")
        self._by_id[sensor.id] = sensor
        return sensor

    def get(self, sensor_id: str) -> Sensor:
        try:
            return self._by_id[sensor_id]
        except KeyError:
            raise KeyError(f"unknown sensor {sensor_id!r}") from None

    def find(self, sensor_id: str) -> Optional[Sensor]:
        return self._by_id.get(sensor_id)

    def remove(self, sensor_id: str) -> bool:
        return self._by_id.pop(sensor_id, None) is not None

    def all(self) -> List[Sensor]:
        return [self._by_id[k] for k in sorted(self._by_id)]

    def for_station(self, station_id: str) -> List[Sensor]:
        return [s for s in self.all() if s.station_id == station_id]

    def for_metric(self, metric: str) -> List[Sensor]:
        return [s for s in self.all() if s.metric == metric]

    def active(self) -> List[Sensor]:
        return [s for s in self.all() if s.status == "active"]

    def __len__(self) -> int:
        return len(self._by_id)

    def __contains__(self, sensor_id: str) -> bool:
        return sensor_id in self._by_id


def fit_calibration(raw_values: List[float],
                    reference_values: List[float]) -> tuple:
    """Least-squares fit ``reference ~= raw * scale + offset``.

    Returns ``(scale, offset)``. Needs at least two distinct raw values.
    """
    if len(raw_values) != len(reference_values) or len(raw_values) < 2:
        raise ValueError("need at least two paired calibration points")
    n = len(raw_values)
    mean_x = sum(raw_values) / n
    mean_y = sum(reference_values) / n
    denom = sum((x - mean_x) ** 2 for x in raw_values)
    if denom == 0:
        raise ValueError("raw calibration values must not all be identical")
    scale = sum((x - mean_x) * (y - mean_y)
                for x, y in zip(raw_values, reference_values)) / denom
    offset = mean_y - scale * mean_x
    return scale, offset


def apply_calibration(sensor: Sensor, raw_values: List[float],
                      reference_values: List[float],
                      calibrated_on: str = "") -> Sensor:
    scale, offset = fit_calibration(raw_values, reference_values)
    sensor.calibration_scale = scale
    sensor.calibration_offset = offset
    if calibrated_on:
        sensor.last_calibrated_on = calibrated_on
    return sensor


def days_since_calibration(sensor: Sensor, today: Optional[date] = None) -> Optional[int]:
    if not sensor.last_calibrated_on:
        return None
    try:
        calibrated = date.fromisoformat(sensor.last_calibrated_on[:10])
    except ValueError:
        return None
    return ((today or date.today()) - calibrated).days


def calibration_due(sensor: Sensor, interval_days: int = 180,
                    today: Optional[date] = None) -> bool:
    age = days_since_calibration(sensor, today)
    return age is None or age >= interval_days
