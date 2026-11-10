"""Errors the API layer turns into JSON error responses."""


class PlannerError(Exception):
    code = "planner_error"
    status = 500

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidTrip(PlannerError):
    code = "invalid_trip"
    status = 400


NO_ROUTE_MESSAGE = "No truck route found between these places. Trucks need a continuous road, so check that both places are connected by land."


class NoRouteFound(PlannerError):
    code = "no_route"
    status = 422


class UpstreamError(PlannerError):
    code = "upstream_unavailable"
    status = 502


class InvalidDeparture(InvalidTrip):
    code = "invalid_departure"


class InvalidRequest(PlannerError):
    code = "invalid_request"
    status = 400
