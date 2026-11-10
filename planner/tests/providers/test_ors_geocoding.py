import httpx
import pytest
import respx
from django.core.cache import cache

from planner.domain.types import LatLon
from planner.providers.ors_geocoding import OrsGeocodingProvider

URL = "https://api.openrouteservice.org/geocode/autocomplete"

PELIAS = {
    "features": [
        {
            "geometry": {"type": "Point", "coordinates": [-104.99, 39.74]},
            "properties": {"label": "Denver, CO, USA", "name": "Denver", "region": "Colorado", "region_a": "CO"},
        },
        {
            "geometry": {"type": "Point", "coordinates": [-95.4, 29.76]},
            "properties": {"label": "Houston, TX, USA", "name": "Houston", "region": "Texas"},
        },
    ]
}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@respx.mock
def test_maps_pelias_features_to_places():
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=PELIAS))
    places = OrsGeocodingProvider(api_key="k").autocomplete("denv", focus=LatLon(40, -105))
    params = route.calls[0].request.url.params
    assert params["boundary.country"] == "US" and params["size"] == "6"
    assert params["focus.point.lat"] == "40.0" and params["focus.point.lon"] == "-105.0"
    assert places[0].label == "Denver, CO, USA"
    assert places[0].region == "CO"
    assert places[0].location == LatLon(39.74, -104.99)
    assert places[1].region == "Texas"  # falls back to the long region name


@respx.mock
def test_short_query_makes_no_request():
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=PELIAS))
    assert OrsGeocodingProvider(api_key="k").autocomplete("de") == []
    assert route.call_count == 0


@respx.mock
def test_same_query_is_cached():
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=PELIAS))
    provider = OrsGeocodingProvider(api_key="k")
    provider.autocomplete("Denver")
    provider.autocomplete("  denver ")
    assert route.call_count == 1
