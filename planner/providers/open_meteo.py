"""Open-Meteo hourly forecast provider (free, no API key)."""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from typing import Sequence

import httpx
from django.conf import settings
from django.core.cache import cache

from planner.domain.errors import UpstreamError
from planner.domain.types import LatLon

from .base import HourlyForecast, grid_key

logger = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
CHUNK_SIZE = 100
HOURLY_VARS = "wind_speed_10m,rain,showers,snowfall"


class OpenMeteoProvider:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=10)

    def hourly(self, points: Sequence[LatLon], start: date, end: date) -> dict[LatLon, HourlyForecast]:
        cells = list(dict.fromkeys(grid_key(p) for p in points))
        result: dict[LatLon, HourlyForecast] = {}
        missing: list[LatLon] = []
        for cell in cells:
            cached = cache.get(self._cache_key(cell, start, end))
            if cached is None:
                missing.append(cell)
            else:
                result[cell] = cached

        chunks = [missing[i : i + CHUNK_SIZE] for i in range(0, len(missing), CHUNK_SIZE)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            fetched = list(pool.map(lambda chunk: self._fetch(chunk, start, end), chunks))
        for chunk, forecasts in zip(chunks, fetched):
            for cell, forecast in zip(chunk, forecasts):
                cache.set(self._cache_key(cell, start, end), forecast, settings.WEATHER_CACHE_SECONDS)
                result[cell] = forecast
        return result

    @staticmethod
    def _cache_key(cell: LatLon, start: date, end: date) -> str:
        return f"wx:{cell.lat}:{cell.lon}:{start}:{end}"

    def _fetch(self, chunk: list[LatLon], start: date, end: date) -> list[HourlyForecast]:
        params = {
            "latitude": ",".join(str(c.lat) for c in chunk),
            "longitude": ",".join(str(c.lon) for c in chunk),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        payload = self._get_with_retry(params)
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(chunk):
            raise UpstreamError("Weather service returned an unexpected response.")
        return [self._parse(loc["hourly"]) for loc in locations]

    def _get_with_retry(self, params: dict):
        last: Exception | None = None
        for _ in range(2):
            try:
                response = self._client.get(URL, params=params)
                if response.status_code == 429 or response.status_code >= 500:
                    last = httpx.HTTPStatusError("retryable", request=response.request, response=response)
                    continue
                response.raise_for_status()
                return response.json()
            except httpx.HTTPError as exc:
                last = exc
        reply = getattr(last, "response", None)
        # The reply says why (e.g. rate limit); without it the host's logs show only a bare 502.
        logger.warning("Open-Meteo failed: %s", f"{reply.status_code} {reply.text[:300]}" if reply is not None else repr(last))
        raise UpstreamError("Weather service is unavailable. Try again in a moment.") from last

    @staticmethod
    def _parse(hourly: dict) -> HourlyForecast:
        def clean(values):
            return tuple(0.0 if v is None else float(v) for v in values)

        rain, showers = clean(hourly["rain"]), clean(hourly["showers"])
        return HourlyForecast(
            start_utc=datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=timezone.utc),
            wind_mph=clean(hourly["wind_speed_10m"]),
            rain_in_hr=tuple(r + s for r, s in zip(rain, showers)),
            snow_in_hr=clean(hourly["snowfall"]),
        )
