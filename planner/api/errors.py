"""One error shape for the whole API: {"error": {"code", "message"}}."""
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from planner.domain.errors import PlannerError


def _flatten(detail, prefix: str = "") -> list[str]:
    if isinstance(detail, dict):
        return [m for key, value in detail.items() for m in _flatten(value, f"{prefix}{key}.")]
    if isinstance(detail, list):
        return [m for item in detail for m in _flatten(item, prefix)]
    return [f"{prefix.rstrip('.')}: {detail}" if prefix else str(detail)]


def _body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def api_exception_handler(exc, context):
    if isinstance(exc, PlannerError):
        return Response(_body(exc.code, exc.message), status=exc.status)
    if isinstance(exc, ValidationError):
        return Response(_body("invalid_request", "; ".join(_flatten(exc.detail))), status=400)
    if isinstance(exc, Throttled):
        return Response(_body("rate_limited", "Too many requests. Wait a few seconds and try again."), status=429)
    response = exception_handler(exc, context)
    if response is not None:
        response.data = _body("error", str(response.data.get("detail", "Request failed.")))
    return response
