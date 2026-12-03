"""One error shape for the whole API: ``{"error": "<message>"}``."""
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .services.errors import ServiceError


def _messages(detail, field=None):
    """Flatten DRF's nested validation errors into readable ``field: message`` strings."""
    if isinstance(detail, dict):
        messages = []
        for key, value in detail.items():
            name = None if key == "non_field_errors" else (f"{field}.{key}" if field else key)
            messages.extend(_messages(value, name))
        return messages
    if isinstance(detail, (list, tuple)):
        messages = []
        for item in detail:
            messages.extend(_messages(item, field))
        return messages
    text = str(detail)
    return [f"{field}: {text}" if field else text]


def custom_exception_handler(exc, context):
    if isinstance(exc, ServiceError):
        return Response({"error": exc.message}, status=exc.status)

    response = drf_exception_handler(exc, context)

    if response is None:
        if isinstance(exc, IntegrityError):
            # Safety net for races that slip past validation (e.g. two concurrent duplicates).
            return Response({"error": "Request conflicts with existing data."}, status=400)
        return None  # genuine bug: let Django produce a 500

    if isinstance(exc, ValidationError):
        message = "; ".join(_messages(exc.detail))
    elif isinstance(response.data, dict) and "detail" in response.data:
        message = str(response.data["detail"])
    else:
        message = "; ".join(_messages(response.data))

    response.data = {"error": message or "Request failed."}
    return response
