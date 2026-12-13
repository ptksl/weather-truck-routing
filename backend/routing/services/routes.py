"""Route options from OSRM, with truck-adjusted timing.

OSRM's public server often returns fewer than three alternatives. When it does, we ask for extra
routes forced through a "via" point to the left and right of the direct line, which yields real
alternative corridors (for example a northern and a southern option) instead of near-copies.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from django.conf import settings

from .geo import LatLon, bearing, haversine_miles, lerp, offset
from .http import UpstreamError, get_json

ROUTE_COUNT = 3
METERS_PER_MILE = 1609.344


class NoRouteError(ValueError):
    pass


@dataclass
class Route:
    coords: list[LatLon]
    cum_miles: list[float]  # distance from origin at each coordinate
    cum_hours: list[float]  # truck driving time from origin at each coordinate
    roads: str = ""  # main roads, e.g. "I 55, I 44"
    via: LatLon | None = None
    id: str = field(default="")

    @property
    def distance_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_hours(self) -> float:
        return self.cum_hours[-1]

    def position_at(self, mile: float) -> tuple[LatLon, float]:
        """Interpolated (lat, lon) and hours-from-departure at a given mile along the route."""
        mile = min(max(mile, 0.0), self.distance_miles)
        i = bisect.bisect_left(self.cum_miles, mile)
        if i == 0:
            return self.coords[0], 0.0
        m0, m1 = self.cum_miles[i - 1], self.cum_miles[i]
        t = 0.0 if m1 == m0 else (mile - m0) / (m1 - m0)
        point = lerp(self.coords[i - 1], self.coords[i], t)
        hours = self.cum_hours[i - 1] + (self.cum_hours[i] - self.cum_hours[i - 1]) * t
        return point, hours


def _build_route(osrm_route: dict, via: LatLon | None = None) -> Route:
    coords: list[LatLon] = [(lat, lon) for lon, lat in osrm_route["geometry"]["coordinates"]]
    seg_m: list[float] = []
    seg_s: list[float] = []
    for leg in osrm_route["legs"]:
        seg_m.extend(leg["annotation"]["distance"])
        seg_s.extend(leg["annotation"]["duration"])

    if len(seg_m) != len(coords) - 1:
        # Leg joins can repeat a vertex; fall back to measuring the geometry ourselves and
        # spreading OSRM's total duration over it proportionally.
        seg_mi = [haversine_miles(a, b) for a, b in zip(coords, coords[1:])]
        total = sum(seg_mi) or 1.0
        seg_h = [osrm_route["duration"] / 3600 * d / total for d in seg_mi]
    else:
        seg_mi = [m / METERS_PER_MILE for m in seg_m]
        seg_h = [s / 3600 for s in seg_s]

    cap = settings.TRUCK_MAX_SPEED_MPH
    cum_miles, cum_hours = [0.0], [0.0]
    for mi, h in zip(seg_mi, seg_h):
        cum_miles.append(cum_miles[-1] + mi)
        cum_hours.append(cum_hours[-1] + max(h, mi / cap))  # trucks never exceed the speed cap

    roads = ", ".join(dict.fromkeys(r.strip() for leg in osrm_route["legs"] for r in leg.get("summary", "").split(",") if r.strip()))
    return Route(coords=coords, cum_miles=cum_miles, cum_hours=cum_hours, roads=roads, via=via)


def _osrm(points: list[LatLon], alternatives: bool) -> list[dict]:
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    try:
        data = _fetch(path, alternatives)
    except UpstreamError as exc:
        if exc.payload.get("code") in ("NoRoute", "NoSegment"):
            raise NoRouteError("No drivable route between these places") from exc
        raise
    if data.get("code") != "Ok":
        raise UpstreamError(f"Routing failed: {data.get('message', data.get('code'))}")
    return data["routes"]


def _fetch(path: str, alternatives: bool) -> dict:
    return get_json(
        f"{settings.OSRM_URL}/route/v1/driving/{path}",
        {
            "alternatives": "3" if alternatives else "false",
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "steps": "true",  # needed for the road-name summary on each leg
        },
        ttl=60 * 60 * 6,
    )


def _is_duplicate(candidate: Route, existing: list[Route]) -> bool:
    for r in existing:
        if abs(candidate.distance_miles - r.distance_miles) / r.distance_miles < 0.01 and \
           abs(candidate.duration_hours - r.duration_hours) / r.duration_hours < 0.01:
            return True
    return False


def get_route_options(origin: LatLon, destination: LatLon) -> list[Route]:
    """Up to three distinct routes, fastest first."""
    base = [_build_route(r) for r in _osrm([origin, destination], alternatives=True)]
    routes: list[Route] = []
    for r in base:
        if not _is_duplicate(r, routes):
            routes.append(r)

    straight = haversine_miles(origin, destination)
    if len(routes) < ROUTE_COUNT and straight > 5:
        mid = lerp(origin, destination, 0.5)
        heading = bearing(origin, destination)
        fastest = routes[0].distance_miles
        for factor in (0.15, 0.3):
            detour = min(max(straight * factor, 10), 200)
            for side in (90, -90):
                if len(routes) >= ROUTE_COUNT:
                    break
                via = offset(mid, heading + side, detour)
                try:
                    candidate = _build_route(_osrm([origin, via, destination], alternatives=False)[0], via)
                except (UpstreamError, NoRouteError):
                    continue
                # Skip detours that loop back on themselves or are far longer than the fastest route.
                if candidate.distance_miles > fastest * 1.5 or _is_duplicate(candidate, routes):
                    continue
                routes.append(candidate)

    routes.sort(key=lambda r: r.duration_hours)
    for i, r in enumerate(routes[:ROUTE_COUNT]):
        r.id = "ABC"[i]
    return routes[:ROUTE_COUNT]
