"""Provider contracts. The rest of the app depends on these, never on a vendor."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import floor
from typing import Protocol, Sequence

from planner.domain.types import LatLon, Place, RawRoute, WeatherSample


def grid_key(p: LatLon) -> LatLon:
    """Snap to the ~1 km grid weather is cached and requested on."""
    return LatLon(round(float(p.lat), 2), round(float(p.lon), 2))


@dataclass(frozen=True)
class HourlyForecast:
    """Hourly weather at one grid cell; entry i is valid at start_utc + i hours."""

    start_utc: datetime
    wind_mph: tuple[float, ...]
    rain_in_hr: tuple[float, ...]
    snow_in_hr: tuple[float, ...]

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    def _hours_from_start(self, when: datetime) -> float:
        return (when - self.start_utc) / timedelta(hours=1)

    def covers(self, when: datetime) -> bool:
        return 0 <= self._hours_from_start(when) < self.hours

    def sample_at(self, when: datetime) -> WeatherSample:
        """Nearest hour, clamped to the available range."""
        i = min(max(floor(self._hours_from_start(when) + 0.5), 0), self.hours - 1)
        return WeatherSample(self.wind_mph[i], self.rain_in_hr[i], self.snow_in_hr[i])


class WeatherProvider(Protocol):
    def hourly(
        self, points: Sequence[LatLon], start: date, end: date
    ) -> dict[LatLon, HourlyForecast]:
        """Forecasts keyed by `grid_key(point)`, covering start..end (UTC dates, inclusive)."""


class RoutingProvider(Protocol):
    def routes(self, origin: LatLon, destination: LatLon, want: int = 3) -> list[RawRoute]:
        """Up to `want` distinct truck routes, fastest first. May return fewer."""


class GeocodingProvider(Protocol):
    def autocomplete(self, text: str, focus: LatLon | None = None) -> list[Place]:
        """Place suggestions for partially typed text, US only."""
