from datetime import datetime, timedelta, timezone

import pytest

from planner.domain.errors import NoRouteFound
from planner.domain.types import LatLon, RiskLevel as R, WeatherSample
from planner.services.trip_planner import PlaceRef, TripPlanner, TripRequest
from planner.tests.fakes import FakeRouting, FakeWeather, line, make_route

DEP = datetime(2026, 11, 10, 8, tzinfo=timezone.utc)
WEST, EAST = LatLon(35, -110), LatLon(35, -100)  # ~566 mi


def request(load=10_000, interval=25, a=WEST, b=EAST):
    return TripRequest(PlaceRef("A", a), PlaceRef("B", b), DEP, load, interval)


def north_route(mph=70):
    return make_route(line(LatLon(36, -110), LatLon(36, -100)), mph, "via I-40")


def south_route(mph=55):
    return make_route(line(LatLon(34, -110), LatLon(34, -100)), mph, "via I-10")


def windy_north(cell, when):
    return WeatherSample(50 if cell.lat >= 35 else 5, 0, 0)


def planner(routes, weather=None, **kw):
    return TripPlanner(FakeRouting(routes), weather or FakeWeather(), bucket_miles=5, max_checkpoints=300, **kw)


def test_recommends_route_with_fewest_severe_miles():
    plan = planner([north_route(), south_route()], FakeWeather(windy_north)).plan(request())
    north, south = plan.routes
    assert north.summary.miles_by_level[R.SEVERE] > 500
    assert south.summary.miles_by_level[R.SEVERE] == 0
    assert plan.recommended_id == south.id
    assert "Avoids" in plan.reason and "Severe" in plan.reason


def test_tags_fastest_safest_and_recommended():
    plan = planner([north_route(), south_route()], FakeWeather(windy_north)).plan(request())
    north, south = plan.routes
    assert "fastest" in north.tags and "fastest" not in south.tags
    assert {"safest", "recommended"} <= set(south.tags)


def test_eta_drives_forecast_hour():
    bad_hour_5 = lambda cell, when: WeatherSample(50 if when == DEP + timedelta(hours=5) else 5, 0, 0)
    plan = planner([south_route()], FakeWeather(bad_hour_5)).plan(request(interval=50))
    cps = plan.routes[0].checkpoints
    severe = {c.index for c in cps if c.risk.level == R.SEVERE}
    expected = {c.index for c in cps if round((c.eta - DEP) / timedelta(hours=1)) == 5}
    assert severe and severe == expected
    assert cps[0].eta == DEP


def test_short_route_has_origin_and_destination_checkpoints():
    short = make_route(line(LatLon(35, -100.07), EAST, 4))
    plan = planner([short]).plan(request(interval=50, a=LatLon(35, -100.07)))
    cps = plan.routes[0].checkpoints
    assert [c.index for c in cps] == [0, 1]
    assert cps[1].mile == pytest.approx(plan.routes[0].summary.total_miles, rel=1e-6)


def test_interval_widened_note():
    plan = TripPlanner(FakeRouting([south_route()]), FakeWeather(), bucket_miles=5, max_checkpoints=10).plan(request(interval=10))
    assert plan.effective_interval_miles in (20, 40, 80)
    assert any("every" in n and "mi" in n for n in plan.notes)
    assert len(plan.routes[0].checkpoints) <= 10


def test_forecast_truncated_flag_when_eta_beyond_data():
    plan = planner([south_route()], FakeWeather(hours=8 + 6)).plan(request())  # data ends 6h after midnight+8h
    route = plan.routes[0]
    assert route.forecast_truncated is True
    assert any("forecast" in n.lower() for n in plan.notes)


def test_fully_covered_forecast_is_not_truncated():
    plan = planner([south_route()]).plan(request())
    assert plan.routes[0].forecast_truncated is False
    assert plan.notes == ["Only 1 distinct truck route was found for this trip."]


def test_fewer_than_three_routes_adds_note_and_three_does_not():
    two = planner([north_route(), south_route()]).plan(request())
    assert "Only 2 distinct truck routes were found for this trip." in two.notes
    three = planner([north_route(), south_route(), make_route(line(LatLon(35, -110), LatLon(35, -100)), 60)]).plan(request())
    assert three.notes == []


def test_no_routes_raises():
    with pytest.raises(NoRouteFound):
        planner([]).plan(request())


def test_weather_fetched_in_single_batch():
    weather = FakeWeather()
    planner([north_route(), south_route()], weather).plan(request())
    assert weather.calls == 1


def test_heatmap_included_with_one_row_per_hour():
    plan = planner([north_route(), south_route()]).plan(request())
    assert len(plan.heatmap.risk) == 49
    assert all(len(row) == len(plan.heatmap.points) for row in plan.heatmap.risk)
