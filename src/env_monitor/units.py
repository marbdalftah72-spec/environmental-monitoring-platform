"""Unit conversions (pure functions, no state).

Supported families: temperature, pressure, wind speed, concentration,
length/rainfall and mass concentration. ``convert`` dispatches by unit name.
"""
from __future__ import annotations

# Each family maps unit -> factor to the family's base unit (linear), except
# temperature which is affine and handled specially.
_PRESSURE_TO_HPA = {"hpa": 1.0, "pa": 0.01, "kpa": 10.0, "mmhg": 1.333223684,
                    "inhg": 33.86388667, "atm": 1013.25, "mbar": 1.0}
_WIND_TO_MS = {"m/s": 1.0, "ms": 1.0, "km/h": 1.0 / 3.6, "kmh": 1.0 / 3.6,
               "mph": 0.44704, "knots": 0.514444, "ft/s": 0.3048}
_CONC_TO_PPM = {"ppm": 1.0, "ppb": 0.001, "ppt": 1e-6, "percent": 10000.0}
_LENGTH_TO_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
_MASS_TO_UGM3 = {"ug/m3": 1.0, "mg/m3": 1000.0, "g/m3": 1_000_000.0}

_FAMILIES = [_PRESSURE_TO_HPA, _WIND_TO_MS, _CONC_TO_PPM, _LENGTH_TO_MM,
             _MASS_TO_UGM3]
_TEMPERATURE = {"celsius", "fahrenheit", "kelvin", "c", "f", "k"}


def _norm(unit: str) -> str:
    return str(unit).strip().lower().replace(" ", "")


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9.0 / 5.0 + 32.0


def fahrenheit_to_celsius(value: float) -> float:
    return (value - 32.0) * 5.0 / 9.0


def celsius_to_kelvin(value: float) -> float:
    return value + 273.15


def kelvin_to_celsius(value: float) -> float:
    return value - 273.15


def _to_celsius(value: float, unit: str) -> float:
    if unit in ("celsius", "c"):
        return value
    if unit in ("fahrenheit", "f"):
        return fahrenheit_to_celsius(value)
    return kelvin_to_celsius(value)  # kelvin / k


def _from_celsius(value: float, unit: str) -> float:
    if unit in ("celsius", "c"):
        return value
    if unit in ("fahrenheit", "f"):
        return celsius_to_fahrenheit(value)
    return celsius_to_kelvin(value)


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert ``value`` between two units of the same family."""
    src, dst = _norm(from_unit), _norm(to_unit)
    number = float(value)
    if src == dst:
        return number
    if src in _TEMPERATURE and dst in _TEMPERATURE:
        return _from_celsius(_to_celsius(number, src), dst)
    for family in _FAMILIES:
        if src in family and dst in family:
            return number * family[src] / family[dst]
    raise ValueError(f"cannot convert from {from_unit!r} to {to_unit!r}")


def supported_units() -> list:
    units = set(_TEMPERATURE)
    for family in _FAMILIES:
        units.update(family)
    return sorted(units)


def dew_point_c(temperature_c: float, humidity_pct: float) -> float:
    """Magnus-formula dew point. Humidity must be in (0, 100]."""
    import math
    if not 0.0 < humidity_pct <= 100.0:
        raise ValueError("humidity_pct must be in (0, 100]")
    a, b = 17.27, 237.7
    alpha = (a * temperature_c) / (b + temperature_c) + math.log(humidity_pct / 100.0)
    return (b * alpha) / (a - alpha)


def heat_index_c(temperature_c: float, humidity_pct: float) -> float:
    """Rothfusz heat-index approximation, returned in Celsius."""
    if not 0.0 <= humidity_pct <= 100.0:
        raise ValueError("humidity_pct must be in [0, 100]")
    t = celsius_to_fahrenheit(temperature_c)
    r = humidity_pct
    hi = (-42.379 + 2.04901523 * t + 10.14333127 * r - 0.22475541 * t * r
          - 0.00683783 * t * t - 0.05481717 * r * r
          + 0.00122874 * t * t * r + 0.00085282 * t * r * r
          - 0.00000199 * t * t * r * r)
    return fahrenheit_to_celsius(hi)


def wind_chill_c(temperature_c: float, wind_speed_ms: float) -> float:
    """Environment Canada wind-chill formula (valid for cold, windy air)."""
    if wind_speed_ms < 0:
        raise ValueError("wind_speed_ms must be >= 0")
    v = wind_speed_ms * 3.6  # km/h
    return (13.12 + 0.6215 * temperature_c - 11.37 * v ** 0.16
            + 0.3965 * temperature_c * v ** 0.16)
