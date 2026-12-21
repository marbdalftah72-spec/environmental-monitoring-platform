"""Data-quality checks: completeness, gaps, outliers, stuck sensors."""
from __future__ import annotations

from datetime import timedelta
from typing import Dict, Iterable, List

from .aggregation import mean, stddev
from .models import Reading


def sorted_readings(readings: Iterable[Reading]) -> List[Reading]:
    return sorted(readings, key=lambda r: r.timestamp)


def completeness(readings: List[Reading], expected_interval_minutes: float,
                 ) -> Dict[str, object]:
    """Fraction of expected samples present between first and last reading."""
    if expected_interval_minutes <= 0:
        raise ValueError("expected_interval_minutes must be > 0")
    if len(readings) < 2:
        return {"count": len(readings), "expected": len(readings),
                "ratio": 1.0 if readings else 0.0}
    ordered = sorted_readings(readings)
    span_minutes = (ordered[-1].moment - ordered[0].moment).total_seconds() / 60.0
    expected = int(span_minutes // expected_interval_minutes) + 1
    return {"count": len(ordered), "expected": expected,
            "ratio": min(1.0, len(ordered) / expected) if expected else 0.0}


def find_gaps(readings: List[Reading], max_gap_minutes: float) -> List[dict]:
    if max_gap_minutes <= 0:
        raise ValueError("max_gap_minutes must be > 0")
    ordered = sorted_readings(readings)
    gaps = []
    for prev, curr in zip(ordered, ordered[1:]):
        gap = (curr.moment - prev.moment).total_seconds() / 60.0
        if gap > max_gap_minutes:
            gaps.append({"after": prev.timestamp, "before": curr.timestamp,
                         "gap_minutes": gap})
    return gaps


def detect_outliers(readings: List[Reading], z_threshold: float = 3.0
                    ) -> List[Reading]:
    """Readings whose z-score exceeds the threshold (needs >= 3 points)."""
    if len(readings) < 3:
        return []
    values = [r.value for r in readings]
    avg, spread = mean(values), stddev(values)
    if spread == 0:
        return []
    return [r for r in readings if abs(r.value - avg) / spread > z_threshold]


def detect_stuck(readings: List[Reading], min_run: int = 5) -> List[dict]:
    """Runs of >= ``min_run`` identical consecutive values (stuck sensor)."""
    if min_run < 2:
        raise ValueError("min_run must be >= 2")
    ordered = sorted_readings(readings)
    runs: List[dict] = []
    start = 0
    for i in range(1, len(ordered) + 1):
        if i == len(ordered) or ordered[i].value != ordered[start].value:
            length = i - start
            if length >= min_run:
                runs.append({"value": ordered[start].value, "length": length,
                             "from": ordered[start].timestamp,
                             "to": ordered[i - 1].timestamp})
            start = i
    return runs


def quality_breakdown(readings: Iterable[Reading]) -> Dict[str, int]:
    result = {"good": 0, "suspect": 0, "bad": 0, "total": 0}
    for reading in readings:
        result[reading.quality] = result.get(reading.quality, 0) + 1
        result["total"] += 1
    return result


def sensor_health(readings: List[Reading],
                  expected_interval_minutes: float = 60.0) -> Dict[str, object]:
    """One-shot health summary used by reports."""
    comp = completeness(readings, expected_interval_minutes)
    gaps = find_gaps(readings, expected_interval_minutes * 2)
    outliers = detect_outliers(readings)
    stuck = detect_stuck(readings)
    score = 100.0
    score -= (1.0 - float(comp["ratio"])) * 40.0
    score -= min(30.0, len(outliers) * 5.0)
    score -= min(30.0, len(stuck) * 15.0)
    return {
        "readings": len(readings), "completeness": comp, "gaps": gaps,
        "outliers": len(outliers), "stuck_runs": stuck,
        "quality": quality_breakdown(readings),
        "health_score": max(0.0, round(score, 1)),
    }


def prune_older_than(readings: List[Reading], days: int,
                     now=None) -> List[Reading]:
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    return [r for r in readings if r.moment >= cutoff]
