"""Core value types shared across the planner domain. No Django, no I/O."""
from dataclasses import dataclass
from enum import IntEnum


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    drivers: tuple[str, ...]


@dataclass(frozen=True)
class RawRoute:
    """A route as returned by a routing provider, before any weather is applied."""

    coords: tuple[LatLon, ...]
    cum_time_s: tuple[float, ...]  # elapsed seconds at each coord; same length as coords
    summary: str  # e.g. "via I-80 and I-76"


@dataclass(frozen=True)
class Place:
    label: str  # full display string, e.g. "Denver, CO, USA"
    name: str  # short name, e.g. "Denver"
    region: str  # state, e.g. "CO"
    location: LatLon
