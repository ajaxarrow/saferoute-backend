from datetime import datetime, timezone

from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from planner.domain.types import LatLon
from planner.providers import build_providers
from planner.services.trip_planner import PlaceRef, TripPlanner, TripRequest

from .departure import resolve_departure
from .presenters import present_plan
from .serializers import PlanRequestSerializer


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _place(data: dict) -> PlaceRef:
    return PlaceRef(label=data["label"], location=LatLon(data["lat"], data["lon"]))


@api_view(["POST"])
@throttle_classes([AnonRateThrottle])
def plan_trip(request):
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    origin, destination = _place(data["origin"]), _place(data["destination"])
    trip = TripRequest(
        origin=origin,
        destination=destination,
        departure_utc=resolve_departure(data["departure_local"], origin.location, utc_now()),
        load_lb=data["load_lb"],
        interval_miles=data["interval_miles"],
    )
    providers = build_providers()
    return Response(present_plan(TripPlanner(providers.routing, providers.weather).plan(trip)))
