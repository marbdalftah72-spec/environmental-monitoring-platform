"""Short-term forecasting: moving average, exponential smoothing, trend."""
from __future__ import annotations

import math
from typing import Dict, List

from .aggregation import mean, stddev


def moving_average_forecast(values: List[float], window: int = 5,
                            horizon: int = 3) -> List[float]:
    if not values:
        raise ValueError("cannot forecast an empty series")
    if window <= 0 or horizon <= 0:
        raise ValueError("window and horizon must be > 0")
    tail = values[-window:]
    return [mean(tail)] * horizon


def exponential_smoothing(values: List[float], alpha: float = 0.3) -> List[float]:
    """Return the smoothed series (same length as the input)."""
    if not values:
        raise ValueError("cannot smooth an empty series")
    if not 0.0 < alpha <= 1.0:
        raise ValueError("alpha must be in (0, 1]")
    smoothed = [float(values[0])]
    for value in values[1:]:
        smoothed.append(alpha * value + (1 - alpha) * smoothed[-1])
    return smoothed


def exponential_forecast(values: List[float], alpha: float = 0.3,
                         horizon: int = 3) -> List[float]:
    if horizon <= 0:
        raise ValueError("horizon must be > 0")
    return [exponential_smoothing(values, alpha)[-1]] * horizon


def linear_trend(values: List[float]) -> Dict[str, float]:
    """Least-squares line over index 0..n-1: slope, intercept, r_squared."""
    if len(values) < 2:
        raise ValueError("need at least two points for a trend")
    n = len(values)
    xs = list(range(n))
    mean_x, mean_y = mean([float(x) for x in xs]), mean(values)
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values)) / denom
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in values)
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, values))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return {"slope": slope, "intercept": intercept, "r_squared": r_squared}


def linear_forecast(values: List[float], horizon: int = 3) -> List[float]:
    if horizon <= 0:
        raise ValueError("horizon must be > 0")
    trend = linear_trend(values)
    start = len(values)
    return [trend["slope"] * (start + i) + trend["intercept"]
            for i in range(horizon)]


def forecast_summary(values: List[float], horizon: int = 3) -> Dict[str, object]:
    """Combine the three methods with a simple uncertainty band."""
    if len(values) < 2:
        raise ValueError("need at least two points to forecast")
    spread = stddev(values)
    linear = linear_forecast(values, horizon)
    return {
        "points": len(values),
        "last": values[-1],
        "trend": linear_trend(values),
        "moving_average": moving_average_forecast(values, horizon=horizon),
        "exponential": exponential_forecast(values, horizon=horizon),
        "linear": linear,
        "band_low": [v - 1.96 * spread for v in linear],
        "band_high": [v + 1.96 * spread for v in linear],
    }


def mean_absolute_error(actual: List[float], predicted: List[float]) -> float:
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual/predicted must be non-empty and equal length")
    return mean([abs(a - p) for a, p in zip(actual, predicted)])


def root_mean_square_error(actual: List[float], predicted: List[float]) -> float:
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual/predicted must be non-empty and equal length")
    return math.sqrt(mean([(a - p) ** 2 for a, p in zip(actual, predicted)]))
