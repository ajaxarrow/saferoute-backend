from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from planner.domain.errors import NO_ROUTE_MESSAGE, NoRouteFound
from planner.domain.geometry import RouteProfile
from planner.domain.simplify import simplify
from planner.providers import build_providers

from planner.services.trip_planner import GEOMETRY_TOLERANCE_MILES

from .plan import _place
from .presenters import _lonlat
from .serializers import RoutePreviewRequestSerializer

PREVIEW_ROUTES = 3


@api_view(["POST"])
@throttle_classes([AnonRateThrottle])
def preview_routes(request):
    """Routes only (no weather): lets the map show the options as soon as both places are chosen."""
    serializer = RoutePreviewRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    origin, destination = _place(serializer.validated_data["origin"]), _place(serializer.validated_data["destination"])

    raws = build_providers().routing.routes(origin.location, destination.location, want=PREVIEW_ROUTES)
    if not raws:
        raise NoRouteFound(NO_ROUTE_MESSAGE)
    routes = []
    for number, raw in enumerate(raws, start=1):
        profile = RouteProfile(raw.coords, raw.cum_time_s)
        routes.append(
            {
                "id": f"route-{number}",
                "label": f"Route {number}",
                "via": raw.summary,
                "total_miles": round(profile.total_miles, 1),
                "duration_s": round(profile.total_seconds),
                "geometry": [_lonlat(p) for p in simplify(raw.coords, GEOMETRY_TOLERANCE_MILES)],
            }
        )
    return Response({"routes": routes})
