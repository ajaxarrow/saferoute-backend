"""Distance/time geometry along a route polyline. Miles and seconds throughout."""
from bisect import bisect_right
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from typing import Sequence

from .types import LatLon

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(a: LatLon, b: LatLon) -> float:
    dlat, dlon = radians(b.lat - a.lat), radians(b.lon - a.lon)
    h = sin(dlat / 2) ** 2 + cos(radians(a.lat)) * cos(radians(b.lat)) * sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


@dataclass(frozen=True)
class ProfilePoint:
    mile: float
    location: LatLon
    elapsed_s: float


class RouteProfile:
    """A polyline with cumulative distance and time, queryable by mile marker."""

    def __init__(self, coords: Sequence[LatLon], cum_time_s: Sequence[float]):
        if len(coords) < 2 or len(coords) != len(cum_time_s):
            raise ValueError("coords and cum_time_s must have equal length >= 2")
        self.coords = tuple(coords)
        self._time = tuple(cum_time_s)
        miles = [0.0]
        for a, b in zip(self.coords, self.coords[1:]):
            miles.append(miles[-1] + haversine_miles(a, b))
        self._miles = tuple(miles)

    @property
    def total_miles(self) -> float:
        return self._miles[-1]

    @property
    def total_seconds(self) -> float:
        return self._time[-1]

    def at(self, mile: float) -> ProfilePoint:
        mile = min(max(mile, 0.0), self.total_miles)
        i = min(bisect_right(self._miles, mile), len(self._miles) - 1)
        i0, i1 = i - 1, i
        span = self._miles[i1] - self._miles[i0]
        t = 0.0 if span == 0 else (mile - self._miles[i0]) / span
        a, b = self.coords[i0], self.coords[i1]
        return ProfilePoint(
            mile=mile,
            location=LatLon(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t),
            elapsed_s=self._time[i0] + (self._time[i1] - self._time[i0]) * t,
        )


def checkpoint_miles(total_miles: float, interval: int, max_count: int) -> tuple[list[float], int]:
    """Mile marks every `interval` miles, always including 0 and the final mile.

    If that would exceed `max_count` marks the interval is doubled until it fits;
    the interval actually used is returned so callers can tell the user.
    """
    effective = interval
    while int(total_miles // effective) + 2 > max_count:
        effective *= 2
    marks: list[float] = [0]
    step = effective
    while step < total_miles:
        marks.append(step)
        step += effective
    marks.append(total_miles)
    return marks, effective
