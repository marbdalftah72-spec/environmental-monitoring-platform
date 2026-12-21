"""Air Quality Index (US EPA breakpoints for PM2.5 and PM10).

The sub-index is linearly interpolated inside the breakpoint band that
contains the concentration; the overall AQI is the maximum sub-index.
"""
from __future__ import annotations

from typing import Dict, Optional

# (conc_low, conc_high, aqi_low, aqi_high)
_PM25_BREAKPOINTS = [
    (0.0, 12.0, 0, 50), (12.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
    (55.5, 150.4, 151, 200), (150.5, 250.4, 201, 300),
    (250.5, 350.4, 301, 400), (350.5, 500.4, 401, 500),
]
_PM10_BREAKPOINTS = [
    (0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
    (255, 354, 151, 200), (355, 424, 201, 300),
    (425, 504, 301, 400), (505, 604, 401, 500),
]

CATEGORIES = [
    (50, "Good", "Air quality is satisfactory."),
    (100, "Moderate", "Acceptable; unusually sensitive people should take care."),
    (150, "Unhealthy for sensitive groups",
     "Sensitive groups may experience health effects."),
    (200, "Unhealthy", "Everyone may begin to experience health effects."),
    (300, "Very unhealthy", "Health alert: risk increased for everyone."),
    (500, "Hazardous", "Health warning of emergency conditions."),
]


def _sub_index(concentration: float, breakpoints: list) -> int:
    if concentration < 0:
        raise ValueError("concentration must be >= 0")
    for conc_low, conc_high, aqi_low, aqi_high in breakpoints:
        if concentration <= conc_high:
            span_c = conc_high - conc_low
            span_a = aqi_high - aqi_low
            value = ((span_a / span_c) * (concentration - conc_low) + aqi_low)
            return int(round(value))
    return 500  # beyond the scale


def pm25_aqi(concentration_ugm3: float) -> int:
    return _sub_index(float(concentration_ugm3), _PM25_BREAKPOINTS)


def pm10_aqi(concentration_ugm3: float) -> int:
    return _sub_index(float(concentration_ugm3), _PM10_BREAKPOINTS)


def category_for(aqi: int) -> Dict[str, str]:
    if aqi < 0:
        raise ValueError("aqi must be >= 0")
    for limit, name, advice in CATEGORIES:
        if aqi <= limit:
            return {"category": name, "advice": advice}
    return {"category": "Hazardous", "advice": CATEGORIES[-1][2]}


def overall_aqi(pm25: Optional[float] = None,
                pm10: Optional[float] = None) -> Dict[str, object]:
    if pm25 is None and pm10 is None:
        raise ValueError("provide at least one of pm25 / pm10")
    sub: Dict[str, int] = {}
    if pm25 is not None:
        sub["pm25"] = pm25_aqi(pm25)
    if pm10 is not None:
        sub["pm10"] = pm10_aqi(pm10)
    dominant = max(sub, key=lambda k: sub[k])
    result: Dict[str, object] = {"aqi": sub[dominant], "dominant": dominant,
                                 "sub_indices": sub}
    result.update(category_for(sub[dominant]))
    return result
