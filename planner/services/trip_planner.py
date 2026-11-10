"""Orchestrates routing, ETA-timed weather lookup, risk scoring and recommendation."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings

from planner.domain.errors import NO_ROUTE_MESSAGE, NoRouteFound
from planner.domain.geometry import RouteProfile, checkpoint_miles
from planner.domain.risk import assess
from planner.domain.scoring import (
    Checkpoint,
    RouteSummary,
    explain,
    rank,
    safest_id,
    segment_miles,
    summarize,
)
from planner.domain.simplify import simplify
from planner.domain.types import LatLon
from planner.providers.base import HourlyForecast, RoutingProvider, WeatherProvider, grid_key

from .heatmap import Heatmap, build_heatmap, heatmap_points, route_membership

GEOMETRY_TOLERANCE_MILES = 0.01
FORECAST_DAYS_AHEAD = 4  # weather window: departure date … +4 days


@dataclass(frozen=True)
class PlaceRef:
    label: str
    location: LatLon


@dataclass(frozen=True)
class TripRequest:
    origin: PlaceRef
    destination: PlaceRef
    departure_utc: datetime
    load_lb: int
    interval_miles: int


@dataclass(frozen=True)
class PlannedRoute:
    id: str
    label: str
    via: str
    tags: list[str]
    summary: RouteSummary
    geometry: list[LatLon]
    checkpoints: list[Checkpoint]
    forecast_truncated: bool


@dataclass(frozen=True)
class TripPlan:
    routes: list[PlannedRoute]
    recommended_id: str
    reason: str
    effective_interval_miles: int
    heatmap: Heatmap
    notes: list[str]


class TripPlanner:
    def __init__(
        self,
        routing: RoutingProvider,
        weather: WeatherProvider,
        bucket_miles: float | None = None,
        max_checkpoints: int | None = None,
    ):
        self._routing, self._weather = routing, weather
        self._bucket = settings.RECOMMEND_BUCKET_MILES if bucket_miles is None else bucket_miles
        self._max_checkpoints = settings.MAX_CHECKPOINTS if max_checkpoints is None else max_checkpoints

    def plan(self, req: TripRequest) -> TripPlan:
        raws = self._routing.routes(req.origin.location, req.destination.location, want=3)
        if not raws:
            raise NoRouteFound(NO_ROUTE_MESSAGE)
        profiles = [RouteProfile(r.coords, r.cum_time_s) for r in raws]

        effective = max(checkpoint_miles(p.total_miles, req.interval_miles, self._max_checkpoints)[1] for p in profiles)
        marks = [checkpoint_miles(p.total_miles, effective, self._max_checkpoints)[0] for p in profiles]
        stops = [[p.at(m) for m in ms] for p, ms in zip(profiles, marks)]

        corridor = heatmap_points(profiles)
        every_point = [s.location for route_stops in stops for s in route_stops] + corridor
        start = req.departure_utc.date()
        forecasts = self._weather.hourly(every_point, start, start + timedelta(days=FORECAST_DAYS_AHEAD))

        built = [self._build_route(i, raw, profile, ms, ss, req, forecasts)
                 for i, (raw, profile, ms, ss) in enumerate(zip(raws, profiles, marks, stops), start=1)]
        summaries = {r.id: r.summary for r in built}
        best_id = rank(summaries, self._bucket)[0]
        fastest_id = min(summaries, key=lambda rid: summaries[rid].duration_s)
        safe_id = safest_id(summaries, self._bucket)
        routes = [self._with_tags(r, best_id, fastest_id, safe_id) for r in built]

        return TripPlan(
            routes=routes,
            recommended_id=best_id,
            reason=explain(best_id, summaries),
            effective_interval_miles=effective,
            heatmap=build_heatmap(
                corridor, forecasts, req.departure_utc, req.load_lb, routes=route_membership(profiles, corridor)
            ),
            notes=self._notes(req, effective, routes),
        )

    def _build_route(self, number, raw, profile, marks, stops, req, forecasts) -> PlannedRoute:
        checkpoints, truncated = [], False
        for index, (stop, seg) in enumerate(zip(stops, segment_miles(marks))):
            eta = req.departure_utc + timedelta(seconds=stop.elapsed_s)
            forecast: HourlyForecast = forecasts[grid_key(stop.location)]
            truncated = truncated or not forecast.covers(eta)
            sample = forecast.sample_at(eta)
            checkpoints.append(
                Checkpoint(index, stop.mile, stop.location, eta, sample, assess(sample, req.load_lb), seg)
            )
        return PlannedRoute(
            id=f"route-{number}",
            label=f"Route {number}",
            via=raw.summary,
            tags=[],
            summary=summarize(checkpoints, profile.total_seconds),
            geometry=simplify(raw.coords, GEOMETRY_TOLERANCE_MILES),
            checkpoints=checkpoints,
            forecast_truncated=truncated,
        )

    @staticmethod
    def _with_tags(route: PlannedRoute, best_id: str, fastest_id: str, safe_id: str) -> PlannedRoute:
        tags = [t for t, rid in (("recommended", best_id), ("fastest", fastest_id), ("safest", safe_id)) if rid == route.id]
        return PlannedRoute(**{**route.__dict__, "tags": tags})

    @staticmethod
    def _notes(req: TripRequest, effective: int, routes: list[PlannedRoute]) -> list[str]:
        notes = []
        if effective != req.interval_miles:
            notes.append(f"Weather is checked every {effective} mi instead of {req.interval_miles} mi to keep this long trip fast.")
        if len(routes) < 3:
            plural = "s were" if len(routes) > 1 else " was"
            notes.append(f"Only {len(routes)} distinct truck route{plural} found for this trip.")
        if any(r.forecast_truncated for r in routes):
            notes.append("The forecast ends before this trip does; the last checkpoints use the final available forecast hour.")
        return notes
