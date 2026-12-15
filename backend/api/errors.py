"""One error envelope for every failure: {"error": {"code", "message", "fields"}}."""
from __future__ import annotations

import logging

from django.core.exceptions import ImproperlyConfigured
from rest_framework import status
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler

from core.http import ProviderError, ProviderRateLimited, ProviderTimeout
from routing.providers.osrm_like import NoRouteFound

logger = logging.getLogger(__name__)


def error_response(code: str, message: str, http_status: int, fields=None) -> Response:
    return Response({"error": {"code": code, "message": message, "fields": fields or {}}}, status=http_status)


def _flatten(detail):
    if isinstance(detail, dict):
        return {k: _flatten(v) for k, v in detail.items()}
    if isinstance(detail, list):
        if all(not isinstance(x, (dict, list)) for x in detail):
            return " ".join(str(x) for x in detail)
        return [_flatten(x) for x in detail]
    return str(detail)


def exception_handler(exc, context):
    if isinstance(exc, ValidationError):
        fields = _flatten(exc.detail)
        if isinstance(fields, dict) and "non_field_errors" in fields:
            message = fields.pop("non_field_errors")
        else:
            message = "Please correct the highlighted fields."
        return error_response("invalid_input", str(message), status.HTTP_400_BAD_REQUEST, fields)
    if isinstance(exc, Throttled):
        return error_response("throttled", "Too many requests - please wait a moment and retry.", 429)
    if isinstance(exc, NoRouteFound):
        return error_response("no_route", exc.user_message, status.HTTP_422_UNPROCESSABLE_ENTITY)
    if isinstance(exc, ProviderRateLimited):
        return error_response("provider_rate_limited", exc.user_message, 503)
    if isinstance(exc, ProviderTimeout):
        return error_response("provider_timeout", exc.user_message, 504)
    if isinstance(exc, ProviderError):
        return error_response("provider_error", exc.user_message, 502)
    if isinstance(exc, ImproperlyConfigured):
        logger.error("configuration error: %s", exc)
        return error_response("server_misconfigured", "The server is not configured correctly.", 500)
    response = drf_handler(exc, context)
    if response is not None:
        return error_response("error", str(getattr(exc, "detail", exc)), response.status_code)
    logger.exception("unhandled error")
    return error_response("internal_error", "Unexpected server error.", 500)
