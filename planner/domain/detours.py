"""Geometry helpers for synthesising alternative routes when a provider cannot.

`via_candidates` proposes waypoints off to either side of a route; the routing
provider asks for a route through each and keeps those that are genuinely
different, as measured by `overlap_ratio`.
"""
from math import asin, atan2, cos, degrees, radians, sin
from typing import Sequence

from .geometry import EARTH_RADIUS_MILES, haversine_miles
from .types import LatLon

DETOUR_FRACTIONS = (0.5, 0.35, 0.65)
MIN_OFFSET_MILES, MAX_OFFSET_MILES, OFFSET_SHARE = 15, 60, 0.15


def _cumulative_miles(coords: Sequence[LatLon]) -> list[float]:
    miles = [0.0]
    for a, b in zip(coords, coords[1:]):
        miles.append(miles[-1] + haversine_miles(a, b))
    return miles


def _bearing_degrees(a: LatLon, b: LatLon) -> float:
    dlon = radians(b.lon - a.lon)
    y = sin(dlon) * cos(radians(b.lat))
    x = cos(radians(a.lat)) * sin(radians(b.lat)) - sin(radians(a.lat)) * cos(radians(b.lat)) * cos(dlon)
    return degrees(atan2(y, x))


def offset_point(p: LatLon, bearing_deg: float, miles: float) -> LatLon:
    """Point `miles` away from `p` along `bearing_deg` (great-circle)."""
    d, brg = miles / EARTH_RADIUS_MILES, radians(bearing_deg)
    lat1, lon1 = radians(p.lat), radians(p.lon)
    lat2 = asin(sin(lat1) * cos(d) + cos(lat1) * sin(d) * cos(brg))
    lon2 = lon1 + atan2(sin(brg) * sin(d) * cos(lat1), cos(d) - sin(lat1) * sin(lat2))
    return LatLon(degrees(lat2), (degrees(lon2) + 540) % 360 - 180)


def via_candidates(base: Sequence[LatLon]) -> list[LatLon]:
    """Waypoints beside the route, nearest-the-middle first, alternating sides."""
    cumulative = _cumulative_miles(base)
    total = cumulative[-1]
    offset = min(max(OFFSET_SHARE * total, MIN_OFFSET_MILES), MAX_OFFSET_MILES)
    candidates: list[LatLon] = []
    for fraction in DETOUR_FRACTIONS:
        target = total * fraction
        i = next(k for k, m in enumerate(cumulative) if m >= target) if total else 1
        i = max(i, 1)
        a, b = base[i - 1], base[i]
        span = cumulative[i] - cumulative[i - 1]
        t = (target - cumulative[i - 1]) / span if span else 0.0
        anchor = LatLon(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t)
        heading = _bearing_degrees(a, b)
        for side in (+90, -90):
            candidates.append(offset_point(anchor, heading + side, offset))
    return candidates


def _resample(coords: Sequence[LatLon], step_miles: float) -> list[LatLon]:
    out = [coords[0]]
    carried = 0.0
    for a, b in zip(coords, coords[1:]):
        seg = haversine_miles(a, b)
        pos = step_miles - carried
        while pos <= seg and seg > 0:
            t = pos / seg
            out.append(LatLon(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t))
            pos += step_miles
        carried = (carried + seg) % step_miles
    out.append(coords[-1])
    return out


def overlap_ratio(a: Sequence[LatLon], b: Sequence[LatLon], tolerance_miles: float = 0.6) -> float:
    """Share of route `a` (sampled every mile) lying within tolerance of route `b`."""
    cell = 0.02
    grid: dict[tuple[int, int], list[LatLon]] = {}
    for p in _resample(b, 0.25):
        grid.setdefault((int(p.lat // cell), int(p.lon // cell)), []).append(p)

    def near(p: LatLon) -> bool:
        ci, cj = int(p.lat // cell), int(p.lon // cell)
        return any(
            haversine_miles(p, q) <= tolerance_miles
            for di in (-1, 0, 1)
            for dj in (-1, 0, 1)
            for q in grid.get((ci + di, cj + dj), ())
        )

    samples = _resample(a, 1.0)
    return sum(near(p) for p in samples) / len(samples)
