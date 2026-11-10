from functools import lru_cache
from zoneinfo import ZoneInfo

from timezonefinder import TimezoneFinder

from planner.domain.types import LatLon


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


def tz_name_at(location: LatLon) -> str:
    """IANA zone name at a location; UTC if none is found (e.g. open water)."""
    return _finder().timezone_at(lat=location.lat, lng=location.lon) or "UTC"


def zone_at(location: LatLon) -> ZoneInfo:
    return ZoneInfo(tz_name_at(location))
