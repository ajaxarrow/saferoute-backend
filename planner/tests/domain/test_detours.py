from planner.domain.detours import overlap_ratio, via_candidates
from planner.domain.geometry import haversine_miles
from planner.domain.types import LatLon


def line(a: LatLon, b: LatLon, n: int = 100) -> list[LatLon]:
    return [LatLon(a.lat + (b.lat - a.lat) * i / n, a.lon + (b.lon - a.lon) * i / n) for i in range(n + 1)]


EAST_WEST = line(LatLon(35, -110), LatLon(35, -100))


def test_via_candidates_are_perpendicular_and_offset():
    candidates = via_candidates(EAST_WEST)
    assert len(candidates) == 6
    first, second = candidates[0], candidates[1]
    assert first.lon == __import__("pytest").approx(-105, abs=0.2)
    assert {first.lat > 35, second.lat > 35} == {True, False}  # one each side
    for c in candidates:
        assert min(haversine_miles(c, p) for p in EAST_WEST) >= 14


def test_overlap_ratio_identical_is_one():
    assert overlap_ratio(EAST_WEST, EAST_WEST) == 1.0


def test_overlap_ratio_disjoint_is_zero():
    assert overlap_ratio(EAST_WEST, line(LatLon(37, -110), LatLon(37, -100))) == 0.0


def test_overlap_ratio_partial():
    half = line(LatLon(35, -110), LatLon(35, -105))
    ratio = overlap_ratio(EAST_WEST, half)
    assert 0.4 < ratio < 0.6
