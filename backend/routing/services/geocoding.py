"""Turn a place name (or a "lat, lon" pair) into coordinates using OpenStreetMap Nominatim."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.conf import settings

from .http import get_json

_LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class GeocodeError(ValueError):
    pass


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float

    def as_dict(self) -> dict:
        return {"name": self.name, "lat": self.lat, "lon": self.lon}


def geocode(query: str) -> Place:
    query = query.strip()
    m = _LATLON.match(query)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise GeocodeError(f"'{query}' is not a valid latitude, longitude")
        return Place(name=f"{lat:.4f}, {lon:.4f}", lat=lat, lon=lon)

    results = get_json(
        f"{settings.NOMINATIM_URL}/search",
        {"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 0},
        ttl=60 * 60 * 24,
    )
    if not results:
        raise GeocodeError(f"Could not find '{query}'")
    top = results[0]
    # Keep the first two parts ("Chicago, Cook County") so labels stay short.
    name = ", ".join(part.strip() for part in top["display_name"].split(",")[:2])
    return Place(name=name, lat=float(top["lat"]), lon=float(top["lon"]))
