from datetime import datetime, timezone

import pytest

from planner.api.departure import resolve_departure
from planner.domain.errors import InvalidDeparture
from planner.domain.types import LatLon

NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
LA = LatLon(34.05, -118.24)


def test_trailing_z_is_an_absolute_utc_instant():
    assert resolve_departure("2026-12-14T13:00:00Z", LA, NOW) == datetime(2026, 12, 14, 13, tzinfo=timezone.utc)


def test_explicit_offset_is_honoured():
    assert resolve_departure("2026-12-14T21:00:00+08:00", LA, NOW) == datetime(2026, 12, 14, 13, tzinfo=timezone.utc)


def test_naive_time_is_origin_wall_clock():
    assert resolve_departure("2026-12-15T05:00", LA, NOW) == datetime(2026, 12, 15, 13, tzinfo=timezone.utc)


def test_now_instant_sent_a_moment_late_is_still_valid():
    assert resolve_departure("2026-12-14T11:59:30Z", LA, NOW).hour == 11


def test_garbage_is_rejected():
    with pytest.raises(InvalidDeparture):
        resolve_departure("", LA, NOW)
