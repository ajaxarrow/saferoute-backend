from rest_framework.decorators import api_view
from rest_framework.response import Response

from planner.domain.types import LatLon
from planner.providers import build_providers


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "")
    focus = None
    if "lat" in request.query_params or "lon" in request.query_params:
        try:
            focus = LatLon(float(request.query_params["lat"]), float(request.query_params["lon"]))
        except (KeyError, ValueError):
            return Response({"error": {"code": "invalid_focus", "message": "lat and lon must be numbers."}}, status=400)

    places = build_providers().geocoding.autocomplete(query, focus)
    return Response(
        {
            "results": [
                {"label": p.label, "name": p.name, "region": p.region, "lat": p.location.lat, "lon": p.location.lon}
                for p in places
            ]
        }
    )
