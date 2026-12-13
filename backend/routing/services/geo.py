"""Small geometry helpers (no GIS dependency needed at this scale)."""

from __future__ import annotations

import math

EARTH_RADIUS_MILES = 3958.8
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def lerp(a: LatLon, b: LatLon, t: float) -> LatLon:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def offset(point: LatLon, bearing_deg: float, miles: float) -> LatLon:
    """Move `miles` from `point` along a compass bearing (flat-earth approximation, fine for < 100 mi)."""
    lat, lon = point
    d_lat = miles * math.cos(math.radians(bearing_deg)) / 69.0
    d_lon = miles * math.sin(math.radians(bearing_deg)) / (69.0 * max(0.2, math.cos(math.radians(lat))))
    return (lat + d_lat, lon + d_lon)


def bearing(a: LatLon, b: LatLon) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    d_lon = math.radians(b[1] - a[1])
    x = math.sin(d_lon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(d_lon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def downsample(coords: list[LatLon], max_points: int) -> list[LatLon]:
    """Keep every n-th point (always keeping both ends) so the client draws a light polyline."""
    if len(coords) <= max_points:
        return coords
    step = math.ceil(len(coords) / max_points)
    out = coords[::step]
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out
