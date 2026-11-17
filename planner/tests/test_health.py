from rest_framework.test import APIClient


def test_health_returns_ok():
    response = APIClient().get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_head_requests_for_uptime_monitors():
    response = APIClient().head("/api/health/")
    assert response.status_code == 200
