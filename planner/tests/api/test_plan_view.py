from datetime import datetime, timezone

import pytest
from rest_framework.test import APIClient

from planner.domain.errors import NO_ROUTE_MESSAGE, NoRouteFound
from planner.domain.types import LatLon
from planner.providers import Providers
from planner.tests.fakes import FakeRouting, FakeWeather, line, make_route

NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
LA, DENVER = LatLon(34.05, -118.24), LatLon(39.74, -104.99)


def two_routes():
    return [
        make_route(line(LA, DENVER), 65, "via I-15 and I-70"),
        make_route(line(LatLon(36, -118.24), DENVER), 60, "via US-50"),
    ]


@pytest.fixture
def use_providers(monkeypatch):
    def install(routing=None, weather=None):
        providers = Providers(routing=routing or FakeRouting(two_routes()), weather=weather or FakeWeather())
        monkeypatch.setattr("planner.api.plan.build_providers", lambda: providers)
        monkeypatch.setattr("planner.api.plan.utc_now", lambda: NOW)

    install()
    return install


def body(**overrides):
    base = {
        "origin": {"label": "Los Angeles, CA", "lat": LA.lat, "lon": LA.lon},
        "destination": {"label": "Denver, CO", "lat": DENVER.lat, "lon": DENVER.lon},
        "departure_local": "2026-12-15T05:00",
        "load_lb": 42_000,
        "interval_miles": 25,
    }
    return {**base, **overrides}


def post(payload):
    return APIClient().post("/api/plan/", payload, format="json")


def test_valid_request_returns_documented_shape(use_providers):
    response = post(body())
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"recommended_route_id", "recommendation_reason", "effective_interval_miles", "notes", "routes", "heatmap"}
    route = data["routes"][0]
    assert set(route) == {"id", "label", "via", "tags", "forecast_truncated", "summary", "geometry", "checkpoints"}
    assert set(route["summary"]) == {"total_miles", "duration_s", "avg_risk", "worst", "miles_by_level"}
    assert set(route["summary"]["miles_by_level"]) == {"LOW", "MODERATE", "HIGH", "SEVERE", "NO_TRAVEL"}
    assert set(route["checkpoints"][0]) == {
        "index", "mile", "lat", "lon", "eta_utc", "tz", "wind_mph", "rain_in_hr", "snow_in_hr", "risk", "drivers",
    }
    assert route["geometry"][0] == pytest.approx([LA.lon, LA.lat])  # [lon, lat]
    assert route["checkpoints"][0]["risk"] == "LOW"
    assert set(data["heatmap"]) == {"points", "hours", "risk", "route_ids"}
    assert len(data["heatmap"]["route_ids"]) == len(data["heatmap"]["points"])
    assert set(sum(data["heatmap"]["route_ids"], [])) <= {"route-1", "route-2"}
    assert data["heatmap"]["hours"] == 49 and len(data["heatmap"]["risk"]) == 49
    assert data["recommended_route_id"] in {r["id"] for r in data["routes"]}


def test_departure_local_uses_origin_timezone(use_providers):
    first = post(body()).json()["routes"][0]["checkpoints"][0]
    assert first["eta_utc"] == "2026-12-15T13:00:00Z"  # 05:00 PST
    assert first["tz"] == "America/Los_Angeles"
    last = post(body()).json()["routes"][0]["checkpoints"][-1]
    assert last["tz"] == "America/Denver"


def test_rejects_departure_in_past_beyond_one_hour(use_providers):
    response = post(body(departure_local="2026-12-14T03:00"))  # 11:00Z, 1h before NOW is ok → 03:00 PST = 11:00Z is -1h
    assert response.status_code == 200  # exactly within the 1-hour grace window
    response = post(body(departure_local="2026-12-14T02:59"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_departure"


def test_rejects_departure_more_than_seven_days_ahead(use_providers):
    response = post(body(departure_local="2026-12-22T05:00"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_departure"


def test_rejects_unparseable_departure(use_providers):
    response = post(body(departure_local="next tuesday"))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_departure"


def test_rejects_load_over_80000(use_providers):
    response = post(body(load_lb=80_001))
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request" and "load_lb" in error["message"]


def test_accepts_boundary_loads(use_providers):
    assert post(body(load_lb=0)).status_code == 200
    assert post(body(load_lb=80_000)).status_code == 200


def test_rejects_interval_not_in_10_25_50(use_providers):
    response = post(body(interval_miles=30))
    assert response.status_code == 400
    assert "interval_miles" in response.json()["error"]["message"]


def test_planner_error_maps_to_status_and_message(use_providers):
    use_providers(routing=FakeRouting(NoRouteFound(NO_ROUTE_MESSAGE)))
    response = post(body())
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "no_route", "message": NO_ROUTE_MESSAGE}}
