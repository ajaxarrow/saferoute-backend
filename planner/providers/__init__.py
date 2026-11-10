"""Provider wiring: the one place that decides which vendor backs each contract."""
from dataclasses import dataclass
from functools import lru_cache

from .base import GeocodingProvider, RoutingProvider, WeatherProvider
from .open_meteo import OpenMeteoProvider
from .ors_geocoding import OrsGeocodingProvider
from .ors_routing import OrsRoutingProvider


@dataclass(frozen=True)
class Providers:
    routing: RoutingProvider
    weather: WeatherProvider
    geocoding: GeocodingProvider


@lru_cache(maxsize=1)
def build_providers() -> Providers:
    return Providers(
        routing=OrsRoutingProvider(),
        weather=OpenMeteoProvider(),
        geocoding=OrsGeocodingProvider(),
    )
