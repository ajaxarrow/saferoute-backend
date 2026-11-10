"""Caches route lookups so the map preview and the full plan cost one upstream call between them."""
from django.core.cache import cache

from planner.domain.types import LatLon, RawRoute

from .base import RoutingProvider

CACHE_SECONDS = 15 * 60


def _key(origin: LatLon, destination: LatLon, want: int) -> str:
    # 4 decimals ≈ 11 m: a re-picked address hits the cache, a different one does not.
    return "route:{:.4f},{:.4f}:{:.4f},{:.4f}:{}".format(origin.lat, origin.lon, destination.lat, destination.lon, want)


class CachedRouting:
    def __init__(self, inner: RoutingProvider, ttl_seconds: int = CACHE_SECONDS):
        self._inner, self._ttl = inner, ttl_seconds

    def routes(self, origin: LatLon, destination: LatLon, want: int = 3) -> list[RawRoute]:
        key = _key(origin, destination, want)
        cached = cache.get(key)
        if cached is not None:
            return cached
        found = self._inner.routes(origin, destination, want)  # raises are not cached
        if found:
            cache.set(key, found, self._ttl)
        return found
