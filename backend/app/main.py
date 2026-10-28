from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.schema_guard import check_schema, current_revision
from app.documents.router import router as documents_router
from app.events import router as events_router
from app.kiosk.router import router as kiosk_router
from app.masters.router import router as masters_router
from app.ocr.router import router as ocr_router
from app.rbac.router import router as rbac_router
from app.reports.router import router as reports_router
from app.users.router import router as users_router
from app.visitors.router import companies_router
from app.visitors.router import router as visitors_router
from app.visits.router import router as visits_router


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if not settings.skip_schema_guard:
            check_schema(get_engine())
        yield

    app = FastAPI(title="DJP VMS API", lifespan=lifespan)

    @app.middleware("http")
    async def body_limit(request: Request, call_next):
        # Reject oversized uploads before FastAPI reads and parses them (and before auth runs).
        # shortcut: checks Content-Length only; chunked bodies are capped by the reverse proxy (Caddy request_body)
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > settings.max_body_bytes:
            return JSONResponse({"detail": "payload_too_large"}, status_code=413)
        return await call_next(request)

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
        visitors_router,
        visits_router,
        ocr_router,
        documents_router,
        reports_router,
        events_router,
    ):
        app.include_router(router, prefix="/api/v1")
    return app
