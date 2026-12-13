"""Hourly forecasts from Open-Meteo for many points at once.

Open-Meteo's free tier counts every location in a request as one call (about 600 a minute), so
lookups are snapped to a 0.1 degree grid (about 7 miles, finer than the weather models), cached
per grid cell, and fetched over a fixed window. Overlapping routes, a new checkpoint interval and
the heatmap then reuse the same cells instead of asking again.
"""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from .geo import LatLon
from .http import get_json

BATCH_SIZE = 50  # locations per request; keeps URLs a sane length
GRID_DEG = 0.1
MAX_FORECAST_DAYS = 15
CACHE_SECONDS = 60 * 30


@dataclass(frozen=True)
class Reading:
    wind_mph: float
    rain_in_hr: float  # rain + convective showers
    snow_in_hr: float
    available: bool = True


MISSING = Reading(0.0, 0.0, 0.0, available=False)


def floor_hour(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def window_hours(hours_needed: int) -> int:
    """Round the window up to whole days so different requests share cached data."""
    return min(MAX_FORECAST_DAYS * 24, max(72, math.ceil(hours_needed / 24) * 24))


class Forecast:
    """Hourly readings for a list of points over a window starting at `start` (UTC, on the hour)."""

    def __init__(self, start: datetime, hours: int, series: list[list[Reading]]):
        self.start = start
        self.hours = hours
        self.series = series  # series[point_index][hour_index]

    def at(self, point_index: int, when: datetime) -> Reading:
        """Reading for the hour closest to `when`."""
        idx = round((when - self.start).total_seconds() / 3600)
        row = self.series[point_index]
        return row[idx] if 0 <= idx < len(row) else MISSING


def _cell(p: LatLon) -> tuple[int, int]:
    return round(p[0] / GRID_DEG), round(p[1] / GRID_DEG)


def _num(values: list, i: int) -> float | None:
    if i >= len(values) or values[i] is None:
        return None
    return float(values[i])


def _fetch_batch(cells: list[tuple[int, int]], start: datetime, hours: int) -> list[list[Reading]]:
    end = start + timedelta(hours=hours - 1)
    params = {
        "latitude": ",".join(f"{c[0] * GRID_DEG:.1f}" for c in cells),
        "longitude": ",".join(f"{c[1] * GRID_DEG:.1f}" for c in cells),
        "hourly": "wind_speed_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    data = get_json(f"{settings.OPEN_METEO_URL}/v1/forecast", params, ttl=0)
    locations = data if isinstance(data, list) else [data]
    out: list[list[Reading]] = []
    for loc in locations:
        h = loc["hourly"]
        row = []
        for i in range(hours):
            wind, rain, showers, snow = (_num(h[k], i) for k in ("wind_speed_10m", "rain", "showers", "snowfall"))
            if wind is None and rain is None and snow is None:
                row.append(MISSING)
            else:
                row.append(Reading(wind or 0.0, (rain or 0.0) + (showers or 0.0), snow or 0.0))
        out.append(row)
    return out


def get_forecast(points: list[LatLon], start: datetime, hours_needed: int) -> Forecast:
    start = floor_hour(start)
    hours = window_hours(hours_needed)
    stamp = start.strftime("%Y%m%d%H")

    cells = [_cell(p) for p in points]
    keys = {c: f"wx:{c[0]}:{c[1]}:{stamp}:{hours}" for c in set(cells)}
    found: dict[tuple[int, int], list[Reading]] = {}
    cached = cache.get_many(list(keys.values()))
    for cell, key in keys.items():
        if key in cached:
            found[cell] = cached[key]

    missing = [c for c in keys if c not in found]
    if missing:
        batches = [missing[i:i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda b: _fetch_batch(b, start, hours), batches))
        fresh = {cell: row for batch, rows in zip(batches, results) for cell, row in zip(batch, rows)}
        cache.set_many({keys[c]: row for c, row in fresh.items()}, CACHE_SECONDS)
        found.update(fresh)

    return Forecast(start, hours, [found[c] for c in cells])
