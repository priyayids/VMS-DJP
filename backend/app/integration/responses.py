"""One response shape for the integration API (the contract other systems build on), success or error:

    {"success": true,  "code": 201, "message": "...", "data": {...},  "timestamp": "...", "request_id": "..."}
    {"success": false, "code": 422, "message": "...", "error": {"type": "...", "details": [...]}, "timestamp": ..., ...}

`code` repeats the HTTP status, `error.type` is a stable machine code to branch on, `message` is for people, and
`request_id` (also the X-Request-ID header) ties a call to the server log. Only /api/integration/* is wrapped; the
admin and kiosk API keep FastAPI's plain format, which our own frontend reads.
"""

import logging
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import datetime
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import clock

PREFIX = "/api/integration/"
log = logging.getLogger("vms.integration")

# Set per request by the middleware in app.main (and sent back as X-Request-ID).
request_id: ContextVar[str] = ContextVar("request_id", default="-")

MESSAGES = {
    "invalid_api_key": "Invalid or revoked API key. Send a valid key in the X-Api-Key header.",
    "ip_not_allowed": "This API key may not be used from your IP address.",
    "rate_limited": "Too many requests. Retry after the number of seconds in the Retry-After header.",
    "invalid_id_type": "Unknown id_type_id. Use an id from GET /options.",
    "invalid_number": "id_number does not match the format of the chosen identity type (see GET /options).",
    "invalid_reference": "Unknown purpose_id or floor_id. Use an id from GET /options.",
    "invalid_image": "The file is not a valid JPEG or PNG image.",
    "invalid_characters": "A text field or the query string contains a NUL character (\\u0000).",
    "invalid_upload": "Unknown, expired or already used upload_id. Upload the image again with POST /uploads.",
    "image_too_large": "Image too large: at most 3 MB per file (1 MB for a face photo once re-encoded).",
    "payload_too_large": "Request body too large (at most 8 MB).",
    "validation_error": "The request is invalid. See error.details for each field.",
    "not_found": "Not found.",
    "method_not_allowed": "Method not allowed on this endpoint.",
    "internal_error": "Unexpected server error. Quote the request_id when contacting the VMS administrator.",
}
_BY_STATUS = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large", 422: "validation_error"}


class FieldError(BaseModel):
    field: str | None = Field(description="The request field at fault; null when the rule spans several fields.")
    message: str


class ErrorBody(BaseModel):
    type: str = Field(description="Stable machine-readable error code, e.g. invalid_number.")
    details: list[FieldError] | None = None


_CODE = Field(description="The HTTP status code, repeated for clients that only read the body.")
_TIME = Field(description="Server time of the response, ISO 8601 in UTC.")
_RID = Field(description="Also in the X-Request-ID header; quote it when reporting a problem.")


class Envelope[T](BaseModel):
    success: Literal[True] = True
    code: int = _CODE
    message: str
    data: T
    timestamp: datetime = _TIME
    request_id: str = _RID


class ErrorEnvelope(BaseModel):
    success: Literal[False] = False
    code: int = _CODE
    message: str
    error: ErrorBody
    timestamp: datetime = _TIME
    request_id: str = _RID


def ok[R: Envelope](response: type[R], data: Any, message: str, code: int = 200) -> R:
    """A success of the endpoint's response class (its own name in the docs, e.g. VisitResponse)."""
    return response(code=code, message=message, data=data, timestamp=clock.now(), request_id=request_id.get())


def error_response(
    status: int, kind: str, details: list[FieldError] | None = None, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    body = ErrorEnvelope(
        code=status,
        message=MESSAGES.get(kind, kind.replace("_", " ").capitalize() + "."),
        error=ErrorBody(type=kind, details=details),
        timestamp=clock.now(),
        request_id=request_id.get(),
    )
    # the header here too: a 500 is answered outside the middleware that normally adds it
    headers = {**(headers or {}), "X-Request-ID": body.request_id}
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


# For the docs: what every integration endpoint may answer besides its success.
ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope, "description": "Missing, invalid or revoked API key."},
    403: {"model": ErrorEnvelope, "description": "The key may not be used from this IP address."},
    413: {"model": ErrorEnvelope, "description": "Body or image too large."},
    422: {"model": ErrorEnvelope, "description": "Invalid request; error.details lists the fields."},
    429: {"model": ErrorEnvelope, "description": "Rate limit reached; see the Retry-After header."},
    500: {"model": ErrorEnvelope, "description": "Unexpected server error; quote request_id."},
}


def _ours(request: Request) -> bool:
    return request.url.path.startswith(PREFIX)


def install(app: FastAPI) -> None:
    """Error handlers that wrap integration errors and leave every other path exactly as FastAPI answers it."""

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if not _ours(request):
            return await http_exception_handler(request, exc)
        kind = exc.detail if isinstance(exc.detail, str) and exc.detail in MESSAGES else None
        kind = kind or (exc.detail if isinstance(exc.detail, str) and "_" in exc.detail else None)
        return error_response(exc.status_code, kind or _BY_STATUS.get(exc.status_code, "error"), headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if not _ours(request):
            return await request_validation_exception_handler(request, exc)
        details = [
            FieldError(
                field=".".join(str(p) for p in e["loc"] if p != "body") or None,
                message=str(e["msg"]).removeprefix("Value error, "),
            )
            for e in exc.errors()
        ]
        return error_response(422, "validation_error", details)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        # Starlette still re-raises after this, so the traceback reaches the server log.
        log.exception("unhandled error, request_id=%s", request_id.get())
        if not _ours(request):
            return PlainTextResponse("Internal Server Error", status_code=500)
        return error_response(500, "internal_error")
