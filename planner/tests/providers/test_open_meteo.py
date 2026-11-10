from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
import respx
from django.core.cache import cache

from planner.domain.errors import UpstreamError
from planner.domain.types import LatLon
from planner.providers.base import HourlyForecast, grid_key
from planner.providers.open_meteo import OpenMeteoProvider

URL = "https://api.open-meteo.com/v1/forecast"
START, END = date(2026, 11, 10), date(2026, 11, 14)


def location_payload(rain=0.0, showers=0.0, wind=10.0, snow=0.0):
    times = [f"2026-11-10T{h:02d}:00" for h in range(24)]
    n = len(times)
    return {
        "hourly": {
            "time": times,
            "wind_speed_10m": [wind] * n,
            "rain": [rain] * n,
            "showers": [showers] * n,
            "snowfall": [snow] * n,
        }
    }


def echo_response(request: httpx.Request) -> httpx.Response:
    count = len(request.url.params["latitude"].split(","))
    body = [location_payload() for _ in range(count)]
    return httpx.Response(200, json=body if count > 1 else body[0])


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@respx.mock
def test_batches_points_in_chunks_of_100():
    route = respx.get(URL).mock(side_effect=echo_response)
    points = [LatLon(30 + i * 0.05, -100) for i in range(250)]
    result = OpenMeteoProvider().hourly(points, START, END)
    assert route.call_count == 3
    assert len(result) == 250


@respx.mock
def test_deduplicates_by_grid_key():
    route = respx.get(URL).mock(side_effect=echo_response)
    result = OpenMeteoProvider().hourly([LatLon(40.001, -105.002), LatLon(40.004, -105.001)], START, END)
    assert route.call_count == 1
    assert len(route.calls[0].request.url.params["latitude"].split(",")) == 1
    assert list(result) == [grid_key(LatLon(40.001, -105.002))]


@respx.mock
def test_maps_units_and_sums_rain_and_showers():
    route = respx.get(URL).mock(
        return_value=httpx.Response(200, json=location_payload(rain=0.10, showers=0.05, wind=33, snow=0.4))
    )
    result = OpenMeteoProvider().hourly([LatLon(40, -105)], START, END)
    params = route.calls[0].request.url.params
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"
    assert params["timezone"] == "UTC"
    assert (params["start_date"], params["end_date"]) == ("2026-11-10", "2026-11-14")
    forecast = result[grid_key(LatLon(40, -105))]
    assert forecast.rain_in_hr[0] == pytest.approx(0.15)
    assert forecast.wind_mph[0] == 33 and forecast.snow_in_hr[0] == 0.4
    assert forecast.start_utc == datetime(2026, 11, 10, tzinfo=timezone.utc)


@respx.mock
def test_uses_cache_on_second_call():
    route = respx.get(URL).mock(side_effect=echo_response)
    provider = OpenMeteoProvider()
    provider.hourly([LatLon(40, -105)], START, END)
    provider.hourly([LatLon(40.001, -105.001)], START, END)
    assert route.call_count == 1


@respx.mock
def test_upstream_failure_raises_upstream_error():
    respx.get(URL).mock(return_value=httpx.Response(500))
    with pytest.raises(UpstreamError):
        OpenMeteoProvider().hourly([LatLon(40, -105)], START, END)


def test_sample_at_clamps_and_covers():
    start = datetime(2026, 11, 10, tzinfo=timezone.utc)
    f = HourlyForecast(start, wind_mph=(1, 2, 3), rain_in_hr=(0, 0, 0.5), snow_in_hr=(0, 0, 0))
    assert f.covers(start + timedelta(hours=2))
    assert not f.covers(start + timedelta(hours=5))
    assert not f.covers(start - timedelta(hours=1))
    assert f.sample_at(start + timedelta(hours=1, minutes=10)).wind_mph == 2
    assert f.sample_at(start + timedelta(hours=1, minutes=40)).wind_mph == 3
    assert f.sample_at(start + timedelta(hours=50)).rain_in_hr == 0.5
    assert f.sample_at(start - timedelta(hours=50)).wind_mph == 1
