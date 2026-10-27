from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.schema_guard import check_schema, current_revision


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if not settings.skip_schema_guard:
            check_schema(get_engine())
        yield

    app = FastAPI(title="DJP VMS API", lifespan=lifespan)

    @app.get("/api/version")
    def version() -> dict:
        return {"version": settings.version_file.read_text().strip(), "schema_revision": current_revision(get_engine())}

    return app
