"""In-memory providers for service and API tests (no HTTP)."""
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from planner.domain.geometry import haversine_miles
from planner.domain.types import LatLon, RawRoute, WeatherSample
from planner.providers.base import HourlyForecast, grid_key

CALM = WeatherSample(5, 0, 0)


def line(a: LatLon, b: LatLon, n: int = 60) -> list[LatLon]:
    return [LatLon(a.lat + (b.lat - a.lat) * i / n, a.lon + (b.lon - a.lon) * i / n) for i in range(n + 1)]


def make_route(coords: list[LatLon], mph: float = 60, summary: str = "via I-80") -> RawRoute:
    cum = [0.0]
    for a, b in zip(coords, coords[1:]):
        cum.append(cum[-1] + haversine_miles(a, b) / mph * 3600)
    return RawRoute(tuple(coords), tuple(cum), summary)


class FakeRouting:
    def __init__(self, routes: list[RawRoute] | Exception):
        self._routes = routes

    def routes(self, origin, destination, want=3):
        if isinstance(self._routes, Exception):
            raise self._routes
        return self._routes[:want]


class FakeWeather:
    """sample_fn(grid_cell, valid_time_utc) -> WeatherSample."""

    def __init__(self, sample_fn: Callable[[LatLon, datetime], WeatherSample] = lambda cell, when: CALM, hours: int | None = None):
        self._fn, self._hours = sample_fn, hours
        self.calls = 0

    def hourly(self, points, start: date, end: date):
        self.calls += 1
        start_dt = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        hours = self._hours or ((end - start).days + 1) * 24
        out = {}
        for p in points:
            cell = grid_key(p)
            samples = [self._fn(cell, start_dt + timedelta(hours=h)) for h in range(hours)]
            out[cell] = HourlyForecast(
                start_utc=start_dt,
                wind_mph=tuple(s.wind_mph for s in samples),
                rain_in_hr=tuple(s.rain_in_hr for s in samples),
                snow_in_hr=tuple(s.snow_in_hr for s in samples),
            )
        return out
