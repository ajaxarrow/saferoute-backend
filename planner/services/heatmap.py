"""Weather-only risk grid along the trip corridor for the 0–48 h forecast slider."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Mapping, Sequence

from planner.domain.geometry import RouteProfile
from planner.domain.risk import assess
from planner.domain.types import LatLon
from planner.providers.base import HourlyForecast, grid_key

HEATMAP_SPACING_MILES = 15
HEATMAP_HOURS = 49  # hour 0 … hour 48 after departure


@dataclass(frozen=True)
class Heatmap:
    points: list[LatLon]
    risk: list[list[int]]  # risk[hour][point_index] = RiskLevel value
    routes: list[tuple[int, ...]] = field(default_factory=list)  # routes[point_index] = 1-based numbers of routes through it


def _route_cells(profile: RouteProfile, spacing_miles: float) -> list[LatLon]:
    cells = []
    mile = 0.0
    while mile < profile.total_miles:
        cells.append(grid_key(profile.at(mile).location))
        mile += spacing_miles
    cells.append(grid_key(profile.at(profile.total_miles).location))
    return cells


def heatmap_points(profiles: Sequence[RouteProfile], spacing_miles: float = HEATMAP_SPACING_MILES) -> list[LatLon]:
    """Grid-snapped, de-duplicated sample points along every route."""
    seen: dict[LatLon, None] = {}
    for profile in profiles:
        for cell in _route_cells(profile, spacing_miles):
            seen.setdefault(cell)
    return list(seen)


def route_membership(
    profiles: Sequence[RouteProfile], points: Sequence[LatLon], spacing_miles: float = HEATMAP_SPACING_MILES
) -> list[tuple[int, ...]]:
    """For each point, the 1-based numbers of the routes it lies on, so the map can show one route's weather."""
    on_route = [set(_route_cells(p, spacing_miles)) for p in profiles]
    return [tuple(n for n, cells in enumerate(on_route, start=1) if grid_key(point) in cells) for point in points]


def build_heatmap(
    points: Sequence[LatLon],
    forecasts: Mapping[LatLon, HourlyForecast],
    departure_utc: datetime,
    load_lb: int,
    hours: int = HEATMAP_HOURS,
    routes: Sequence[tuple[int, ...]] = (),
) -> Heatmap:
    risk = []
    for h in range(hours):
        when = departure_utc + timedelta(hours=h)
        risk.append([int(assess(forecasts[grid_key(p)].sample_at(when), load_lb).level) for p in points])
    return Heatmap(points=list(points), risk=risk, routes=list(routes))
