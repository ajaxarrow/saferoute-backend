"""Polyline simplification (Douglas–Peucker) to keep API payloads and map layers light."""
from math import cos, radians
from typing import Sequence

from .types import LatLon

MILES_PER_DEGREE = 69.0


def simplify(coords: Sequence[LatLon], tolerance_miles: float) -> list[LatLon]:
    """Drop vertices that deviate less than `tolerance_miles` from the simplified line."""
    n = len(coords)
    if n <= 2:
        return list(coords)
    scale = cos(radians(coords[n // 2].lat))
    xy = [(p.lon * scale * MILES_PER_DEGREE, p.lat * MILES_PER_DEGREE) for p in coords]

    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        (x1, y1), (x2, y2) = xy[lo], xy[hi]
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        far_i, far_d = -1, tolerance_miles
        for i in range(lo + 1, hi):
            px, py = xy[i]
            if length == 0:
                d = ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
            else:
                d = abs(dy * (px - x1) - dx * (py - y1)) / length
            if d > far_d:
                far_i, far_d = i, d
        if far_i != -1:
            keep[far_i] = True
            stack.append((lo, far_i))
            stack.append((far_i, hi))
    return [p for p, k in zip(coords, keep) if k]
