"""Domain objects → JSON-ready dicts (the documented API shape)."""
from planner.domain.types import LatLon, RiskLevel
from planner.services.trip_planner import PlannedRoute, TripPlan

from .timezones import tz_name_at


def _lonlat(p: LatLon) -> list[float]:
    return [round(p.lon, 5), round(p.lat, 5)]


def _iso_utc(dt) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def present_route(route: PlannedRoute) -> dict:
    s = route.summary
    return {
        "id": route.id,
        "label": route.label,
        "via": route.via,
        "tags": route.tags,
        "forecast_truncated": route.forecast_truncated,
        "summary": {
            "total_miles": round(s.total_miles, 1),
            "duration_s": round(s.duration_s),
            "avg_risk": round(s.avg_risk, 2),
            "worst": s.worst.name,
            "miles_by_level": {level.name: round(s.miles_by_level[level], 1) for level in RiskLevel},
        },
        "geometry": [_lonlat(p) for p in route.geometry],
        "checkpoints": [
            {
                "index": c.index,
                "mile": round(c.mile, 1),
                "lat": round(c.location.lat, 5),
                "lon": round(c.location.lon, 5),
                "eta_utc": _iso_utc(c.eta),
                "tz": tz_name_at(c.location),
                "wind_mph": round(c.weather.wind_mph, 1),
                "rain_in_hr": round(c.weather.rain_in_hr, 2),
                "snow_in_hr": round(c.weather.snow_in_hr, 2),
                "risk": c.risk.level.name,
                "drivers": list(c.risk.drivers),
            }
            for c in route.checkpoints
        ],
    }


def present_plan(plan: TripPlan) -> dict:
    return {
        "recommended_route_id": plan.recommended_id,
        "recommendation_reason": plan.reason,
        "effective_interval_miles": plan.effective_interval_miles,
        "notes": plan.notes,
        "routes": [present_route(r) for r in plan.routes],
        "heatmap": {
            "points": [_lonlat(p) for p in plan.heatmap.points],
            "hours": len(plan.heatmap.risk),
            "risk": plan.heatmap.risk,
            "route_ids": [[f"route-{n}" for n in numbers] for numbers in plan.heatmap.routes],
        },
    }
