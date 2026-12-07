import json
from pathlib import Path

import httpx
import pytest
import respx

from planner.domain.errors import InvalidTrip, NoRouteFound, UpstreamError
from planner.domain.types import LatLon
from planner.providers.ors_routing import OrsRoutingProvider

URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
FIXTURE = json.loads((Path(__file__).parent.parent / "fixtures" / "ors_directions.json").read_text())

LA, DENVER = LatLon(34.05, -118.24), LatLon(39.74, -104.99)
NEAR_A, NEAR_B = LatLon(40.00, -105.00), LatLon(40.20, -105.00)  # ~14 miles


def line(points, n=120):
    out = []
    for a, b in zip(points, points[1:]):
        out += [LatLon(a.lat + (b.lat - a.lat) * i / n, a.lon + (b.lon - a.lon) * i / n) for i in range(n)]
    return out + [points[-1]]


def collection(*routes):
    """routes: (coords, duration_s) pairs → ORS-shaped GeoJSON."""
    features = []
    for coords, seconds in routes:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[c.lon, c.lat] for c in coords]},
                "properties": {
                    "segments": [
                        {"steps": [{"distance": 1, "duration": seconds, "name": "-", "way_points": [0, len(coords) - 1]}]}
                    ],
                    "summary": {"distance": 1, "duration": seconds},
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


BASE = line([LA, DENVER])
DUPLICATE = [LatLon(p.lat + 0.001, p.lon) for p in BASE]
DISTINCT = line([LA, LatLon(37.5, -112), DENVER])


def sequence(*bodies):
    """respx side_effect returning each body in turn (last one repeats)."""
    calls = iter(range(10_000))

    def handler(request):
        body = bodies[min(next(calls), len(bodies) - 1)]
        return httpx.Response(200, json=body)

    return handler


def provider():
    return OrsRoutingProvider(api_key="test-key")


@respx.mock
def test_native_alternatives_used_for_short_trip():
    route = respx.post(URL).mock(
        return_value=httpx.Response(200, json={"features": FIXTURE["features"] * 2})
    )
    routes = provider().routes(NEAR_A, NEAR_B)
    assert route.call_count == 1
    payload = json.loads(route.calls[0].request.content)
    assert payload["alternative_routes"]["target_count"] == 3
    assert route.calls[0].request.headers["Authorization"] == "test-key"
    assert len(routes) == 2


@respx.mock
def test_cum_time_monotonic_and_matches_total_duration():
    respx.post(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    (r,) = provider().routes(NEAR_A, NEAR_B)
    assert len(r.cum_time_s) == len(r.coords) == 5
    assert r.cum_time_s[0] == 0 and r.cum_time_s[1] == pytest.approx(600)
    assert r.cum_time_s[-1] == pytest.approx(2400)
    assert all(b >= a for a, b in zip(r.cum_time_s, r.cum_time_s[1:]))
    assert r.coords[0] == LatLon(40.0, -105.0)  # lon/lat swapped into LatLon


@respx.mock
def test_summary_names_main_roads():
    respx.post(URL).mock(return_value=httpx.Response(200, json=FIXTURE))
    (r,) = provider().routes(NEAR_A, NEAR_B)
    assert r.summary == "via I-25 and US-36"


@respx.mock
def test_long_trip_uses_detours_and_drops_duplicates():
    route = respx.post(URL).mock(
        side_effect=sequence(
            collection((BASE, 50_000)),
            collection((DUPLICATE, 50_100)),
            collection((DISTINCT, 56_000)),
            collection((DUPLICATE, 50_100)),
        )
    )
    routes = provider().routes(LA, DENVER)
    assert len(routes) == 2
    assert routes[0].cum_time_s[-1] < routes[1].cum_time_s[-1]  # fastest first
    first_payload = json.loads(route.calls[0].request.content)
    assert "alternative_routes" not in first_payload
    via_payload = json.loads(route.calls[1].request.content)
    assert len(via_payload["coordinates"]) == 3 and via_payload["radiuses"] == [-1, -1, -1]


@respx.mock
def test_slow_detour_is_rejected():
    respx.post(URL).mock(
        side_effect=sequence(collection((BASE, 50_000)), collection((DISTINCT, 50_000 * 2)))
    )
    assert len(provider().routes(LA, DENVER)) == 1


@respx.mock
def test_stops_after_four_detour_calls():
    route = respx.post(URL).mock(
        side_effect=sequence(collection((BASE, 50_000)), collection((DUPLICATE, 50_100)))
    )
    routes = provider().routes(LA, DENVER)
    assert route.call_count == 5
    assert len(routes) == 1


def test_same_origin_destination_raises_invalid_trip():
    with pytest.raises(InvalidTrip):
        provider().routes(LA, LatLon(LA.lat + 0.001, LA.lon))


@respx.mock
def test_ors_2010_maps_to_no_route_found():
    respx.post(URL).mock(
        return_value=httpx.Response(404, json={"error": {"code": 2010, "message": "Could not find routable point"}})
    )
    with pytest.raises(NoRouteFound):
        provider().routes(LA, DENVER)


@respx.mock
def test_429_maps_to_upstream_error():
    respx.post(URL).mock(return_value=httpx.Response(429, json={"error": "quota"}))
    with pytest.raises(UpstreamError):
        provider().routes(LA, DENVER)
