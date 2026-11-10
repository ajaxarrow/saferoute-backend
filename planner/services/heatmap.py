"""Weather-only risk grid along the trip corridor for the 0–48 h forecast slider."""
from dataclasses import dataclass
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


def heatmap_points(profiles: Sequence[RouteProfile], spacing_miles: float = HEATMAP_SPACING_MILES) -> list[LatLon]:
    """Grid-snapped, de-duplicated sample points along every route."""
    seen: dict[LatLon, None] = {}
    for profile in profiles:
        mile = 0.0
        while mile < profile.total_miles:
            seen.setdefault(grid_key(profile.at(mile).location))
            mile += spacing_miles
        seen.setdefault(grid_key(profile.at(profile.total_miles).location))
    return list(seen)


def build_heatmap(
    points: Sequence[LatLon],
    forecasts: Mapping[LatLon, HourlyForecast],
    departure_utc: datetime,
    load_lb: int,
    hours: int = HEATMAP_HOURS,
) -> Heatmap:
    risk = []
    for h in range(hours):
        when = departure_utc + timedelta(hours=h)
        risk.append([int(assess(forecasts[grid_key(p)].sample_at(when), load_lb).level) for p in points])
    return Heatmap(points=list(points), risk=risk)
