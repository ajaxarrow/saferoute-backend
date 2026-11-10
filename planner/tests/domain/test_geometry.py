import pytest

from planner.domain.geometry import RouteProfile, checkpoint_miles, haversine_miles
from planner.domain.types import LatLon


def test_haversine_known_pair():
    la, vegas = LatLon(34.0522, -118.2437), LatLon(36.1699, -115.1398)
    assert haversine_miles(la, vegas) == pytest.approx(228, abs=4)


@pytest.fixture
def line():
    coords = [LatLon(0, 0), LatLon(0, 0.1), LatLon(0, 0.3)]
    return RouteProfile(coords, cum_time_s=[0, 600, 1800])


def test_profile_totals(line):
    assert line.total_seconds == 1800
    assert line.total_miles == pytest.approx(haversine_miles(LatLon(0, 0), LatLon(0, 0.3)), rel=1e-6)


def test_profile_interpolates_location_and_time(line):
    first_leg = haversine_miles(LatLon(0, 0), LatLon(0, 0.1))
    at_vertex = line.at(first_leg)
    assert at_vertex.elapsed_s == pytest.approx(600, abs=0.01)
    assert at_vertex.location.lon == pytest.approx(0.1, abs=1e-6)

    midpoint = line.at(first_leg + (line.total_miles - first_leg) / 2)
    assert midpoint.elapsed_s == pytest.approx(1200, abs=0.01)
    assert midpoint.location.lon == pytest.approx(0.2, abs=1e-6)


def test_profile_clamps_out_of_range(line):
    assert line.at(-5).location == LatLon(0, 0)
    assert line.at(-5).elapsed_s == 0
    end = line.at(10_000)
    assert end.location.lon == pytest.approx(0.3)
    assert end.elapsed_s == 1800
    assert end.mile == pytest.approx(line.total_miles)


def test_checkpoint_miles_25():
    assert checkpoint_miles(60, 25, 300) == ([0, 25, 50, 60], 25)


def test_checkpoint_miles_exact_multiple():
    assert checkpoint_miles(50, 25, 300) == ([0, 25, 50], 25)


def test_checkpoint_miles_short_route():
    assert checkpoint_miles(5, 50, 300) == ([0, 5], 50)


def test_checkpoint_miles_widens_interval():
    marks, effective = checkpoint_miles(3000, 10, 300)
    assert len(marks) <= 300
    assert effective in (20, 40, 80)
    assert marks[0] == 0 and marks[-1] == 3000
    assert all(b > a for a, b in zip(marks, marks[1:]))
