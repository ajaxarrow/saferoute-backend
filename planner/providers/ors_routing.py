"""OpenRouteService truck routing (driving-hgv profile).

The public API only offers native alternative routes for trips under 100 km,
so for longer trips alternatives are synthesised by routing through waypoints
placed beside the fastest route and keeping the results that differ enough.
"""
from collections import defaultdict

import httpx
from django.conf import settings

from planner.domain.detours import overlap_ratio, via_candidates
from planner.domain.errors import InvalidTrip, NoRouteFound, UpstreamError
from planner.domain.geometry import haversine_miles
from planner.domain.types import LatLon, RawRoute

BASE_URL = "https://api.openrouteservice.org"
DIRECTIONS_PATH = "/v2/directions/driving-hgv/geojson"
NATIVE_ALTERNATIVES_MAX_MILES = 60  # ORS public cap is 100 km (~62 mi)
MAX_DETOUR_CALLS = 4
MAX_OVERLAP = 0.85
MAX_DETOUR_SLOWDOWN = 1.8
SAME_PLACE_MILES = 0.5
NO_ROUTE_CODES = {2003, 2004, 2009, 2010}


class OrsRoutingProvider:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self._api_key = settings.ORS_API_KEY if api_key is None else api_key
        self._client = client or httpx.Client(timeout=30)

    def routes(self, origin: LatLon, destination: LatLon, want: int = 3) -> list[RawRoute]:
        straight = haversine_miles(origin, destination)
        if straight < SAME_PLACE_MILES:
            raise InvalidTrip("Origin and destination are the same place.")
        if straight < NATIVE_ALTERNATIVES_MAX_MILES:
            found = self._directions([origin, destination], alternatives=True)
        else:
            found = self._with_detours(origin, destination, want)
        return sorted(found[:want], key=lambda r: r.cum_time_s[-1])

    def _with_detours(self, origin: LatLon, destination: LatLon, want: int) -> list[RawRoute]:
        accepted = [self._directions([origin, destination])[0]]
        fastest = accepted[0].cum_time_s[-1]
        for via in via_candidates(accepted[0].coords)[:MAX_DETOUR_CALLS]:
            if len(accepted) >= want:
                break
            try:
                candidate = self._directions([origin, via, destination])[0]
            except NoRouteFound:
                continue
            if candidate.cum_time_s[-1] > fastest * MAX_DETOUR_SLOWDOWN:
                continue
            if any(overlap_ratio(candidate.coords, r.coords) > MAX_OVERLAP for r in accepted):
                continue
            accepted.append(candidate)
        return accepted

    def _directions(self, stops: list[LatLon], alternatives: bool = False) -> list[RawRoute]:
        body: dict = {"coordinates": [[p.lon, p.lat] for p in stops]}
        if alternatives:
            body["alternative_routes"] = {"target_count": 3, "share_factor": 0.6, "weight_factor": 1.6}
        if len(stops) > 2:
            body["radiuses"] = [-1] * len(stops)  # snap waypoints to the nearest road at any distance
        try:
            response = self._client.post(
                BASE_URL + DIRECTIONS_PATH, json=body, headers={"Authorization": self._api_key}
            )
        except httpx.HTTPError as exc:
            raise UpstreamError("Routing service is unavailable. Try again in a moment.") from exc
        self._raise_for_error(response)
        return [self._parse(f) for f in response.json()["features"]]

    @staticmethod
    def _raise_for_error(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 429:
            raise UpstreamError("Routing service is busy (rate limit). Try again in a minute.")
        try:
            code = response.json()["error"]["code"]
        except (ValueError, KeyError, TypeError):
            code = None
        if code in NO_ROUTE_CODES:
            raise NoRouteFound("No truck route found between these places. Check both are in the US.")
        raise UpstreamError("Routing service returned an error. Try again in a moment.")

    @staticmethod
    def _parse(feature: dict) -> RawRoute:
        coords = tuple(LatLon(lat, lon) for lon, lat in feature["geometry"]["coordinates"])
        steps = [s for seg in feature["properties"]["segments"] for s in seg["steps"]]
        return RawRoute(
            coords=coords, cum_time_s=_cumulative_time(coords, steps), summary=_summary(steps)
        )


def _cumulative_time(coords: tuple[LatLon, ...], steps: list[dict]) -> tuple[float, ...]:
    """Spread each step's duration over its vertices in proportion to distance."""
    cum = [0.0] * len(coords)
    for step in steps:
        i, j = step["way_points"]
        if j <= i:
            continue
        lengths = [haversine_miles(coords[k - 1], coords[k]) for k in range(i + 1, j + 1)]
        total = sum(lengths)
        elapsed = 0.0
        for k, length in zip(range(i + 1, j + 1), lengths):
            share = length / total if total else 1 / (j - i)
            elapsed += step["duration"] * share
            cum[k] = cum[i] + elapsed
    for k in range(1, len(cum)):  # steps are contiguous, but never let time run backwards
        cum[k] = max(cum[k], cum[k - 1])
    return tuple(cum)


def _summary(steps: list[dict]) -> str:
    distance_by_name: dict[str, float] = defaultdict(float)
    for step in steps:
        name = step.get("name", "").strip()
        if name and name != "-":
            distance_by_name[name] += step.get("distance", 0)
    top = sorted(distance_by_name, key=distance_by_name.get, reverse=True)[:2]
    return "via " + " and ".join(top) if top else ""
