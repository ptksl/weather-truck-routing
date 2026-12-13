"""Ties it together: routes -> checkpoints -> weather at ETA -> risk -> recommendation, plus the heatmap."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import LatLon, bearing, downsample, offset
from .geocoding import Place, geocode
from .risk import Risk, assess, risk_score
from .routes import Route, get_route_options
from .weather import Forecast, MISSING, floor_hour, get_forecast

CHECKPOINT_INTERVALS = (10, 25, 50)
HEATMAP_HOURS = 48
MAX_HEATMAP_POINTS = 220
MAX_POLYLINE_POINTS = 1500


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: datetime  # timezone-aware
    load_lb: float
    interval_miles: int = 25


# ---------------------------------------------------------------- checkpoints


@dataclass
class Checkpoint:
    mile: float
    point: LatLon
    eta: datetime
    covers_miles: float  # route miles this sample represents (half-way to each neighbour)


def build_checkpoints(route: Route, interval_miles: float, departure: datetime) -> list[Checkpoint]:
    """A checkpoint every `interval_miles` from the origin, plus one at the destination."""
    total = route.distance_miles
    miles = [i * interval_miles for i in range(int(total // interval_miles) + 1)]
    if total - miles[-1] > 0.5 or len(miles) == 1:
        miles.append(total)
    else:
        miles[-1] = total  # destination is within half a mile of the last checkpoint; merge them

    checkpoints = []
    for i, mile in enumerate(miles):
        lo = (miles[i - 1] + mile) / 2 if i > 0 else 0.0
        hi = (mile + miles[i + 1]) / 2 if i + 1 < len(miles) else total
        point, hours = route.position_at(mile)
        checkpoints.append(Checkpoint(mile, point, departure + timedelta(hours=hours), hi - lo))
    return checkpoints


# ---------------------------------------------------------------- scoring


def summarize(checkpoints: list[dict], distance: float) -> dict:
    miles_by_level = {r.key: 0.0 for r in Risk}
    weighted = 0.0
    for cp in checkpoints:
        miles_by_level[cp["level"]] += cp["covers_miles"]
        weighted += Risk[cp["level"].upper()] * cp["covers_miles"]
    worst = max((Risk[cp["level"].upper()] for cp in checkpoints), default=Risk.LOW)
    return {
        "miles_by_level": {k: round(v, 1) for k, v in miles_by_level.items()},
        "avg_risk": round(weighted / distance, 3) if distance else 0.0,
        "max_level": worst.key,
        "max_level_label": worst.label,
    }


def ranking_key(route: dict) -> tuple:
    """Lower is better. Order from the brief, with No Travel miles ranked worse than Severe miles."""
    s = route["summary"]
    m = s["miles_by_level"]
    return (round(m["no_travel"], 1), round(m["severe"], 1), round(m["high"], 1), round(s["avg_risk"], 3), route["duration_hours"])


_KEY_TEXT = (
    "fewer No Travel miles",
    "fewer Severe miles",
    "fewer High-risk miles",
    "a lower average risk",
)


def _fmt_hours(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60}h {minutes % 60}m" if minutes >= 60 else f"{minutes} min"


def recommend(routes: list[dict]) -> tuple[str, str]:
    """Return (route id, one-line reason) for the best route.

    The reason compares the pick with the fastest route when the pick is slower (the trade-off a
    driver cares about), otherwise with the runner-up.
    """
    ranked = sorted(routes, key=ranking_key)
    for i, r in enumerate(ranked, start=1):
        r["rank"] = i
    best = ranked[0]
    if len(ranked) == 1:
        return best["id"], f"Route {best['id']} is the only route found."
    fastest = min(routes, key=lambda r: r["duration_hours"])
    other = fastest if fastest is not best else ranked[1]
    a, b = ranking_key(best), ranking_key(other)
    idx = next((i for i in range(len(a)) if a[i] != b[i]), len(a) - 1)
    gap = _fmt_hours(abs(best["duration_hours"] - other["duration_hours"]))
    if idx == len(a) - 1:
        reason = f"Route {best['id']} is recommended: its weather risk is the same as Route {other['id']}, and it is {gap} faster"
    else:
        reason = f"Route {best['id']} is recommended: it has {_KEY_TEXT[idx]} than Route {other['id']}"
        if best["duration_hours"] > other["duration_hours"]:
            reason += f", for {gap} of extra driving"
    return best["id"], reason + "."


# ---------------------------------------------------------------- plan


def resolve_places(req: TripRequest) -> tuple[Place, Place]:
    return geocode(req.origin), geocode(req.destination)


def plan_trip(req: TripRequest) -> dict:
    origin, destination = resolve_places(req)
    routes = get_route_options((origin.lat, origin.lon), (destination.lat, destination.lon))

    per_route = [build_checkpoints(r, req.interval_miles, req.departure) for r in routes]
    all_points = [cp.point for cps in per_route for cp in cps]
    longest = max(r.duration_hours for r in routes)
    forecast = get_forecast(all_points, req.departure, hours_needed=math.ceil(longest) + 2)

    out_routes = []
    idx = 0
    for route, cps in zip(routes, per_route):
        rows = []
        for cp in cps:
            reading = forecast.at(idx, cp.eta)
            idx += 1
            a = assess(reading.wind_mph, reading.rain_in_hr, reading.snow_in_hr, req.load_lb)
            rows.append({
                "mile": round(cp.mile, 1),
                "lat": round(cp.point[0], 5),
                "lon": round(cp.point[1], 5),
                "eta": cp.eta.isoformat(),
                "wind_mph": round(reading.wind_mph, 1),
                "rain_in_hr": round(reading.rain_in_hr, 3),
                "snow_in_hr": round(reading.snow_in_hr, 3),
                "forecast_available": reading.available,
                "level": a.level.key,
                "level_label": a.level.label,
                "reasons": list(a.reasons),
                "covers_miles": round(cp.covers_miles, 2),
            })
        out_routes.append({
            "id": route.id,
            "name": f"Route {route.id}",
            "roads": route.roads,
            "distance_miles": round(route.distance_miles, 1),
            "duration_hours": round(route.duration_hours, 2),
            "arrival": (req.departure + timedelta(hours=route.duration_hours)).isoformat(),
            "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in downsample(route.coords, MAX_POLYLINE_POINTS)],
            "checkpoints": rows,
            "summary": summarize(rows, route.distance_miles),
        })

    best_id, reason = recommend(out_routes)
    for r in out_routes:
        r["recommended"] = r["id"] == best_id
    return {
        "origin": origin.as_dict(),
        "destination": destination.as_dict(),
        "departure": req.departure.isoformat(),
        "load_lb": req.load_lb,
        "interval_miles": req.interval_miles,
        "routes": out_routes,
        "recommended_route_id": best_id,
        "recommendation_reason": reason,
    }


# ---------------------------------------------------------------- heatmap


def corridor_points(routes: list[Route]) -> tuple[list[LatLon], float]:
    """A deduplicated grid of points covering a band around every route. Returns (points, cell size in miles)."""
    longest = max(r.distance_miles for r in routes)
    spacing = max(8.0, longest / 35)  # miles between samples along each route
    lateral = spacing  # band reaches 2 x spacing either side of the road

    while True:
        cell_deg = spacing / 69.0
        seen: dict[tuple[int, int], LatLon] = {}
        for r in routes:
            n = max(2, int(r.distance_miles // spacing) + 1)
            for i in range(n):
                mile = min(r.distance_miles, i * spacing)
                here, _ = r.position_at(mile)
                ahead, _ = r.position_at(min(r.distance_miles, mile + 2))
                behind, _ = r.position_at(max(0.0, mile - 2))
                heading = bearing(behind, ahead)
                for k in (-2, -1, 0, 1, 2):
                    p = offset(here, heading + 90, k * lateral) if k else here
                    cell = (round(p[0] / cell_deg), round(p[1] / cell_deg))
                    seen.setdefault(cell, (cell[0] * cell_deg, cell[1] * cell_deg))
        if len(seen) <= MAX_HEATMAP_POINTS:
            return list(seen.values()), spacing
        spacing *= 1.25
        lateral = spacing


def heatmap(req: TripRequest) -> dict:
    """Risk score (0-4) for every corridor point, for each hour 0..48 after departure."""
    origin, destination = resolve_places(req)
    routes = get_route_options((origin.lat, origin.lon), (destination.lat, destination.lon))
    points, cell_miles = corridor_points(routes)
    start = floor_hour(req.departure)
    hours = HEATMAP_HOURS + 1
    forecast: Forecast = get_forecast(points, start, hours_needed=hours)

    frames = []
    for h in range(hours):
        frame = []
        for i in range(len(points)):
            reading = forecast.series[i][h] if h < len(forecast.series[i]) else MISSING
            frame.append(risk_score(reading.wind_mph, reading.rain_in_hr, reading.snow_in_hr, req.load_lb) if reading.available else None)
        frames.append(frame)

    return {
        "start": start.isoformat(),
        "hours": [(start + timedelta(hours=h)).isoformat() for h in range(hours)],
        "points": [[round(lat, 4), round(lon, 4)] for lat, lon in points],
        "cell_miles": round(cell_miles, 2),
        "frames": frames,  # frames[hour][point] -> score 0..4 (None if no forecast)
    }
