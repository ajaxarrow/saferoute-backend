import httpx
import respx
from django.core.cache import cache
from rest_framework.test import APIClient

from planner.tests.providers.test_ors_geocoding import PELIAS, URL


@respx.mock
def test_geocode_view_returns_flat_results():
    cache.clear()
    respx.get(URL).mock(return_value=httpx.Response(200, json=PELIAS))
    response = APIClient().get("/api/geocode/", {"q": "denver"})
    assert response.status_code == 200
    first = response.json()["results"][0]
    assert first == {
        "label": "Denver, CO, USA", "name": "Denver", "region": "CO", "lat": 39.74, "lon": -104.99,
    }


def test_geocode_view_short_query_is_empty():
    response = APIClient().get("/api/geocode/", {"q": "d"})
    assert response.json() == {"results": []}


def test_geocode_view_rejects_bad_focus():
    response = APIClient().get("/api/geocode/", {"q": "denver", "lat": "abc", "lon": "1"})
    assert response.status_code == 400
