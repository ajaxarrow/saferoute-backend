from datetime import datetime, timedelta, timezone

from planner.domain.errors import InvalidDeparture
from planner.domain.types import LatLon

from .timezones import zone_at

PAST_GRACE = timedelta(hours=1)
MAX_AHEAD = timedelta(days=7)


def resolve_departure(departure_local: str, origin: LatLon, now: datetime) -> datetime:
    """Interpret a wall-clock departure ("2026-12-15T05:00") in the origin's time zone → UTC."""
    try:
        naive = datetime.fromisoformat(departure_local.strip().replace("Z", "+00:00"))  # py3.10 rejects "Z"
    except ValueError:
        raise InvalidDeparture("Departure time isn't a valid date and time.") from None
    local = naive if naive.tzinfo else naive.replace(tzinfo=zone_at(origin))
    departure = local.astimezone(timezone.utc)
    if departure < now - PAST_GRACE:
        raise InvalidDeparture("Departure time is in the past. Choose Now or a later time.")
    if departure > now + MAX_AHEAD:
        raise InvalidDeparture("Weather forecasts only reach 7 days ahead. Choose an earlier departure.")
    return departure
