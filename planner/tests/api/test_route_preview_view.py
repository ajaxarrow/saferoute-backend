import pytest
from rest_framework.test import APIClient

from planner.domain.errors import NoRouteFound
from planner.domain.types import LatLon
from planner.providers import Providers
from planner.tests.fakes import FakeRouting, FakeWeather, line, make_route

LA, DENVER = LatLon(34.05, -118.24), LatLon(39.74, -104.99)
BODY = {
    "origin": {"label": "Los Angeles", "lat": LA.lat, "lon": LA.lon},
    "destination": {"label": "Denver", "lat": DENVER.lat, "lon": DENVER.lon},
}


@pytest.fixture
def use_routing(monkeypatch):
    def install(routing):
        providers = Providers(routing=routing, weather=FakeWeather())
        monkeypatch.setattr("planner.api.routes.build_providers", lambda: providers)

    return install


def test_returns_each_route_with_geometry_and_totals(use_routing):
    use_routing(FakeRouting([make_route(line(LA, DENVER), 65, "via I-15"), make_route(line(LatLon(36, -118), DENVER), 60, "via US-50")]))
    response = APIClient().post("/api/routes/", BODY, format="json")

    assert response.status_code == 200
    routes = response.json()["routes"]
    assert [r["id"] for r in routes] == ["route-1", "route-2"]
    first = routes[0]
    assert first["via"] == "via I-15"
    assert first["total_miles"] > 800
    assert first["duration_s"] > 0
    assert first["geometry"][0] == [round(LA.lon, 5), round(LA.lat, 5)]


def test_no_route_is_a_422_with_the_standard_error_shape(use_routing):
    use_routing(FakeRouting(NoRouteFound("No truck route found.")))
    response = APIClient().post("/api/routes/", BODY, format="json")
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "no_route", "message": "No truck route found."}}


def test_missing_destination_is_a_400(use_routing):
    use_routing(FakeRouting([]))
    response = APIClient().post("/api/routes/", {"origin": BODY["origin"]}, format="json")
    assert response.status_code == 400
