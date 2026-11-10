import pytest

from planner.domain.simplify import simplify
from planner.domain.types import LatLon


def test_collinear_points_collapse_to_endpoints():
    pts = [LatLon(35, -110 + i * 0.01) for i in range(500)]
    assert simplify(pts, 0.01) == [pts[0], pts[-1]]


def test_corner_is_kept():
    leg1 = [LatLon(35, -110 + i * 0.01) for i in range(50)]
    leg2 = [LatLon(35 + i * 0.01, -109.51) for i in range(1, 50)]
    out = simplify(leg1 + leg2, 0.01)
    assert out[0] == leg1[0] and out[-1] == leg2[-1]
    assert LatLon(35, -109.51) in out or leg1[-1] in out
    assert 3 <= len(out) <= 4


def test_short_input_unchanged():
    pts = [LatLon(1, 1), LatLon(2, 2)]
    assert simplify(pts, 0.01) == pts
    assert simplify(pts[:1], 0.01) == pts[:1]
