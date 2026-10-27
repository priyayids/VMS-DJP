from fastapi import FastAPI

from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="DJP VMS API")

    @app.get("/api/version")
    def version() -> dict:
        return {"version": settings.version_file.read_text().strip(), "schema_revision": None}

    return app
