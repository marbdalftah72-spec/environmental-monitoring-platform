"""Aggregation: descriptive statistics, time buckets, rolling windows."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

from .models import Reading


def _values(readings: Iterable[Reading]) -> List[float]:
    return [r.value for r in readings]


def mean(values: List[float]) -> float:
    if not values:
        raise ValueError("mean of empty sequence")
    return sum(values) / len(values)


def median(values: List[float]) -> float:
    if not values:
        raise ValueError("median of empty sequence")
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def percentile(values: List[float], pct: float) -> float:
    if not values:
        raise ValueError("percentile of empty sequence")
    if not 0.0 <= pct <= 100.0:
        raise ValueError("pct must be in [0, 100]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[int(rank)]
    return ordered[low] * (high - rank) + ordered[high] * (rank - low)


def stddev(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((v - avg) ** 2 for v in values) / (len(values) - 1))


def describe(values: List[float]) -> Dict[str, float]:
    """Full descriptive summary; empty input yields count 0 and NaN-free zeros."""
    if not values:
        return {"count": 0, "mean": 0.0, "median": 0.0, "min": 0.0, "max": 0.0,
                "stddev": 0.0, "p95": 0.0, "sum": 0.0}
    return {
        "count": len(values), "mean": mean(values), "median": median(values),
        "min": min(values), "max": max(values), "stddev": stddev(values),
        "p95": percentile(values, 95), "sum": sum(values),
    }


def describe_readings(readings: Iterable[Reading]) -> Dict[str, float]:
    return describe(_values(readings))


def bucket_key(moment: datetime, granularity: str) -> str:
    moment = moment.astimezone(timezone.utc)
    if granularity == "hour":
        return moment.strftime("%Y-%m-%dT%H:00")
    if granularity == "day":
        return moment.strftime("%Y-%m-%d")
    if granularity == "month":
        return moment.strftime("%Y-%m")
    raise ValueError(f"unknown granularity {granularity!r} (hour|day|month)")


def bucketize(readings: Iterable[Reading], granularity: str = "hour"
              ) -> Dict[str, Dict[str, float]]:
    groups: Dict[str, List[float]] = defaultdict(list)
    for reading in readings:
        groups[bucket_key(reading.moment, granularity)].append(reading.value)
    return {key: describe(groups[key]) for key in sorted(groups)}


def rolling_mean(values: List[float], window: int) -> List[float]:
    if window <= 0:
        raise ValueError("window must be > 0")
    out: List[float] = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        out.append(mean(values[start:i + 1]))
    return out


def latest_per_sensor(readings: Iterable[Reading]) -> Dict[str, Reading]:
    latest: Dict[str, Reading] = {}
    for reading in readings:
        current = latest.get(reading.sensor_id)
        if current is None or reading.timestamp > current.timestamp:
            latest[reading.sensor_id] = reading
    return latest


def filter_window(readings: Iterable[Reading],
                  start: Optional[datetime] = None,
                  end: Optional[datetime] = None) -> List[Reading]:
    out = []
    for reading in readings:
        moment = reading.moment
        if start is not None and moment < start:
            continue
        if end is not None and moment > end:
            continue
        out.append(reading)
    return sorted(out, key=lambda r: (r.sensor_id, r.timestamp))


def last_hours(readings: Iterable[Reading], hours: float,
               now: Optional[datetime] = None) -> List[Reading]:
    now = now or datetime.now(timezone.utc)
    return filter_window(readings, start=now - timedelta(hours=hours), end=now)
