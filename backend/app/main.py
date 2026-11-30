import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from app.audit.router import router as audit_router
from app.audit.service import client_ip
from app.auth.router import router as auth_router
from app.building.router import router as building_settings_router
from app.core.config import get_settings
from app.core.db import get_db, get_engine
from app.core.logs import setup_logging
from app.core.schema_guard import check_schema, current_revision
from app.documents.cleanup import cleanup_loop
from app.documents.router import router as documents_router
from app.events import router as events_router
from app.integration import keys as integration_keys
from app.integration import responses as integration_responses
from app.integration import router as integration
from app.kiosk.devices import router as kiosk_devices_router
from app.kiosk.router import router as kiosk_router
from app.masters.router import router as masters_router
from app.ocr.router import router as ocr_router
from app.ops.health import health_loop, record_error
from app.rbac.router import router as rbac_router
from app.reports.router import router as reports_router
from app.users.router import router as users_router
from app.visitors.router import companies_router, id_types_router
from app.visitors.router import router as visitors_router
from app.visits.router import router as visits_router

log = logging.getLogger("vms.request")


async def _has_nul(request: Request) -> bool:
    """A NUL character in the query string or a JSON body (uploads are binary and are not looked at)."""
    if "%00" in request.url.query:
        return True
    if "json" not in request.headers.get("content-type", ""):
        return False
    body = await request.body()  # cached by Starlette: the endpoint still reads it
    return b"\\u0000" in body or b"\x00" in body


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if not settings.skip_schema_guard:
            check_schema(get_engine())
        cleanup = asyncio.create_task(cleanup_loop())  # expired temporary images, every 15 minutes
        health = asyncio.create_task(health_loop())  # hourly health check for the maintenance report
        yield
        cleanup.cancel()
        health.cancel()

    # docs pages are declared below, with the DJP favicon instead of FastAPI's
    app = FastAPI(title="DJP VMS API", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def body_limit(request: Request, call_next):
        # Reject oversized uploads before FastAPI reads and parses them (and before auth runs).
        # shortcut: checks Content-Length only; chunked bodies are capped by the reverse proxy (Caddy request_body)
        client_ip.set(request.client.host if request.client else None)  # for the audit rows of this request
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex  # a caller's id is kept for tracing
        integration_responses.request_id.set(rid)
        length = request.headers.get("content-length")
        integration = request.url.path.startswith(integration_responses.PREFIX)
        if length and length.isdigit() and int(length) > settings.max_body_bytes:
            if integration:
                response = integration_responses.error_response(413, "payload_too_large")
            else:
                response = JSONResponse({"detail": "payload_too_large"}, status_code=413)
        elif await _has_nul(request):
            # PostgreSQL refuses NUL in text: answer 422 here instead of a 500 from deep inside a query.
            if integration:
                response = integration_responses.error_response(422, "invalid_characters")
            else:
                response = JSONResponse({"detail": "invalid_characters"}, status_code=422)
        else:
            start = time.perf_counter()
            try:
                response = await call_next(request)
            except Exception as e:
                log.exception("unhandled error", extra={"fields": {"request_id": rid, "path": request.url.path}})
                await asyncio.to_thread(record_error, rid, request.method, request.url.path, 500, e)
                raise
            if response.status_code >= 500:
                await asyncio.to_thread(record_error, rid, request.method, request.url.path, response.status_code, None)
            log.info(
                "request",
                extra={
                    "fields": {
                        "request_id": rid,
                        "method": request.method,
                        "path": request.url.path,  # no query string: searches carry names and ID numbers
                        "status": response.status_code,
                        "ms": round((time.perf_counter() - start) * 1000),
                        "ip": request.client.host if request.client else None,
                    }
                },
            )
        response.headers["X-Request-ID"] = rid
        return response

    @app.get("/api/version")
    def version() -> dict:
        return {"version": settings.version_file.read_text().strip(), "schema_revision": current_revision(get_engine())}

    for router in (
        auth_router,
        audit_router,
        rbac_router,
        users_router,
        masters_router,
        kiosk_router,
        companies_router,
        id_types_router,
        visitors_router,
        visits_router,
        ocr_router,
        documents_router,
        reports_router,
        events_router,
        integration_keys.router,
        kiosk_devices_router,
        building_settings_router,
    ):
        app.include_router(router, prefix="/api/v1")

    integration_responses.install(app)  # the envelope for /api/integration/* errors

    # Integration API: its own docs, reachable through the proxy (/api/*) for the other system's developers; the
    # internal /docs (not proxied) leaves it out, and its docs show nothing else.
    app.include_router(integration.router)

    def split_schema(mine: bool) -> dict:
        if mine:  # the router's own routes already carry the full /api/integration/v1 path
            routes = integration.router.routes
            return get_openapi(
                title="DJP VMS — Integration API", version="1", description=integration.DESCRIPTION, routes=routes
            )
        # FastAPI keeps an included router as one entry (original_router), so leave that entry out
        rest = [r for r in app.routes if getattr(r, "original_router", None) is not integration.router]
        return get_openapi(title=app.title, version=app.version, routes=rest)

    def internal_openapi() -> dict:
        if not app.openapi_schema:
            app.openapi_schema = split_schema(False)
        return app.openapi_schema

    app.openapi = internal_openapi

    icon = "/api/docs-icon.png"  # under /api so it also loads through the proxy for the integration docs

    @app.get(icon, include_in_schema=False)
    def docs_icon():
        return FileResponse(Path(__file__).with_name("core") / "docs-icon.png", media_type="image/png")

    @app.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(openapi_url="/openapi.json", title=app.title, swagger_favicon_url=icon)

    @app.get("/redoc", include_in_schema=False)
    def redoc():
        return get_redoc_html(openapi_url="/openapi.json", title=app.title, redoc_favicon_url=icon)

    if settings.integration_docs:

        @app.get("/api/integration/openapi.json", include_in_schema=False)
        def integration_openapi(db: Session = Depends(get_db)) -> dict:
            return integration.add_examples(split_schema(True), db)

        @app.get("/api/integration/docs", include_in_schema=False)
        def integration_docs():
            return get_swagger_ui_html(
                openapi_url="/api/integration/openapi.json", title="DJP VMS — Integration API", swagger_favicon_url=icon
            )

    return app
