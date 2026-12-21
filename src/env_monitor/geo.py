"""Geographic helpers: distances, bounding boxes, nearest-station search."""
from __future__ import annotations

import math
from typing import Iterable, List, Optional, Tuple

from .models import Station
from .validation import validate_latitude, validate_longitude

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    validate_latitude(lat1); validate_longitude(lon1)
    validate_latitude(lat2); validate_longitude(lon2)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (math.sin(d_phi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial great-circle bearing from point 1 to point 2, in [0, 360)."""
    validate_latitude(lat1); validate_longitude(lon1)
    validate_latitude(lat2); validate_longitude(lon2)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lambda = math.radians(lon2 - lon1)
    x = math.sin(d_lambda) * math.cos(phi2)
    y = (math.cos(phi1) * math.sin(phi2)
         - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda))
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def bounding_box(latitude: float, longitude: float,
                 radius_km: float) -> Tuple[float, float, float, float]:
    """Return (min_lat, min_lon, max_lat, max_lon) around a point."""
    validate_latitude(latitude); validate_longitude(longitude)
    if radius_km < 0:
        raise ValueError("radius_km must be >= 0")
    lat_delta = radius_km / 110.574
    cos_lat = max(0.01, abs(math.cos(math.radians(latitude))))
    lon_delta = radius_km / (111.320 * cos_lat)
    return (max(-90.0, latitude - lat_delta), max(-180.0, longitude - lon_delta),
            min(90.0, latitude + lat_delta), min(180.0, longitude + lon_delta))


def within_radius(station: Station, latitude: float, longitude: float,
                  radius_km: float) -> bool:
    return haversine_km(station.latitude, station.longitude,
                        latitude, longitude) <= radius_km


def stations_within(stations: Iterable[Station], latitude: float,
                    longitude: float, radius_km: float) -> List[Station]:
    found = [s for s in stations if within_radius(s, latitude, longitude, radius_km)]
    return sorted(found, key=lambda s: haversine_km(
        s.latitude, s.longitude, latitude, longitude))


def nearest_station(stations: Iterable[Station], latitude: float,
                    longitude: float) -> Optional[Tuple[Station, float]]:
    best: Optional[Tuple[Station, float]] = None
    for station in stations:
        distance = haversine_km(station.latitude, station.longitude,
                                latitude, longitude)
        if best is None or distance < best[1]:
            best = (station, distance)
    return best


def centroid(stations: Iterable[Station]) -> Optional[Tuple[float, float]]:
    points = [(s.latitude, s.longitude) for s in stations]
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points),
            sum(p[1] for p in points) / len(points))
