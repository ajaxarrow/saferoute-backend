from django.core.cache import cache

from planner.domain.errors import NoRouteFound
from planner.domain.types import LatLon
from planner.providers.cached_routing import CachedRouting
from planner.tests.fakes import FakeRouting, line, make_route

A, B = LatLon(34.05, -118.24), LatLon(39.74, -104.99)


class CountingRouting(FakeRouting):
    calls = 0

    def routes(self, origin, destination, want=3):
        self.calls += 1
        return super().routes(origin, destination, want)


def setup_function():
    cache.clear()


def test_second_identical_request_does_not_hit_the_provider():
    inner = CountingRouting([make_route(line(A, B))])
    routing = CachedRouting(inner)
    first = routing.routes(A, B, want=3)
    second = routing.routes(A, B, want=3)
    assert first == second
    assert inner.calls == 1


def test_endpoints_are_matched_at_street_level_precision():
    inner = CountingRouting([make_route(line(A, B))])
    routing = CachedRouting(inner)
    routing.routes(A, B)
    routing.routes(LatLon(A.lat + 0.00001, A.lon), B)
    assert inner.calls == 1


def test_different_trips_are_cached_separately():
    inner = CountingRouting([make_route(line(A, B))])
    routing = CachedRouting(inner)
    routing.routes(A, B)
    routing.routes(B, A)
    assert inner.calls == 2


def test_failures_are_not_cached():
    inner = CountingRouting(NoRouteFound("nope"))
    routing = CachedRouting(inner)
    for _ in range(2):
        try:
            routing.routes(A, B)
        except NoRouteFound:
            pass
    assert inner.calls == 2
