"""OpenRouteService (Pelias) place autocomplete, restricted to the US."""
import httpx
from django.conf import settings
from django.core.cache import cache

from planner.domain.errors import UpstreamError
from planner.domain.types import LatLon, Place

URL = "https://api.openrouteservice.org/geocode/autocomplete"
MIN_QUERY_CHARS = 3
RESULT_COUNT = 6


class OrsGeocodingProvider:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None):
        self._api_key = settings.ORS_API_KEY if api_key is None else api_key
        self._client = client or httpx.Client(timeout=10)

    def autocomplete(self, text: str, focus: LatLon | None = None) -> list[Place]:
        query = " ".join(text.lower().split())
        if len(query) < MIN_QUERY_CHARS:
            return []
        key = f"geo:{query}:{round(focus.lat, 1) if focus else ''}:{round(focus.lon, 1) if focus else ''}"
        cached = cache.get(key)
        if cached is not None:
            return cached

        params = {"text": query, "boundary.country": "US", "size": str(RESULT_COUNT)}
        if focus:
            params["focus.point.lat"], params["focus.point.lon"] = str(float(focus.lat)), str(float(focus.lon))
        try:
            response = self._client.get(URL, params=params, headers={"Authorization": self._api_key})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError("Place search is unavailable. Try again in a moment.") from exc

        places = [self._to_place(f) for f in response.json()["features"]]
        cache.set(key, places, settings.GEOCODE_CACHE_SECONDS)
        return places

    @staticmethod
    def _to_place(feature: dict) -> Place:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"][:2]
        return Place(
            label=props["label"],
            name=props.get("name", props["label"]),
            region=props.get("region_a") or props.get("region", ""),
            location=LatLon(lat, lon),
        )
