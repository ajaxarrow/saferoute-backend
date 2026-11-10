from datetime import datetime, timezone

from planner.domain.geometry import RouteProfile
from planner.domain.types import LatLon, WeatherSample
from planner.providers.base import grid_key
from planner.services.heatmap import build_heatmap, heatmap_points, route_membership
from planner.tests.fakes import FakeWeather, line, make_route

DEP = datetime(2026, 11, 10, 8, tzinfo=timezone.utc)


def profile(coords):
    r = make_route(coords)
    return RouteProfile(r.coords, r.cum_time_s)


EAST_WEST = line(LatLon(35, -110), LatLon(35, -100))


def test_points_deduped_across_routes():
    one = heatmap_points([profile(EAST_WEST)], spacing_miles=15)
    two = heatmap_points([profile(EAST_WEST), profile(EAST_WEST)], spacing_miles=15)
    assert len(one) == len(two) > 30
    assert len({grid_key(p) for p in two}) == len(two)


def test_shape_is_hours_by_points():
    points = heatmap_points([profile(EAST_WEST)], spacing_miles=15)
    forecasts = FakeWeather().hourly(points, DEP.date(), DEP.date().replace(day=14))
    heat = build_heatmap(points, forecasts, DEP, load_lb=10_000, hours=49)
    assert len(heat.risk) == 49 and all(len(r) == len(points) for r in heat.risk)
    assert set(v for row in heat.risk for v in row) == {0}


def test_load_rules_applied():
    points = [LatLon(35, -105)]
    windy = FakeWeather(lambda cell, when: WeatherSample(50, 0, 0))
    forecasts = windy.hourly(points, DEP.date(), DEP.date().replace(day=14))
    light = build_heatmap(points, forecasts, DEP, load_lb=10_000, hours=3)
    heavy = build_heatmap(points, forecasts, DEP, load_lb=35_000, hours=3)
    assert light.risk[0][0] == 3  # SEVERE
    assert heavy.risk[0][0] == 4  # NO_TRAVEL


NORTH = line(LatLon(36, -110), LatLon(36, -100))


def test_each_point_knows_which_routes_pass_through_it():
    profiles = [profile(EAST_WEST), profile(NORTH)]
    points = heatmap_points(profiles, spacing_miles=15)
    membership = route_membership(profiles, points, spacing_miles=15)
    assert len(membership) == len(points)
    assert set(membership) == {(1,), (2,)}  # parallel routes share nothing
    assert all(grid_key(p).lat == 35 for p, m in zip(points, membership) if m == (1,))


def test_a_shared_stretch_belongs_to_both_routes():
    profiles = [profile(EAST_WEST), profile(EAST_WEST)]
    points = heatmap_points(profiles, spacing_miles=15)
    assert set(route_membership(profiles, points, spacing_miles=15)) == {(1, 2)}


def test_build_heatmap_carries_the_membership():
    points = heatmap_points([profile(EAST_WEST)], spacing_miles=15)
    forecasts = FakeWeather().hourly(points, DEP.date(), DEP.date().replace(day=14))
    membership = [(1,)] * len(points)
    heat = build_heatmap(points, forecasts, DEP, load_lb=10_000, hours=2, routes=membership)
    assert heat.routes == membership
