# DJP VMS API (FastAPI). Build from the repo root: docker build -f deploy/server-windows/api.Dockerfile .
FROM python:3.12-slim

# OpenCV (pulled in by RapidOCR) needs these shared libraries even when headless.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY VERSION /app/VERSION
RUN uv sync --frozen --no-dev

ENV PATH=/app/.venv/bin:$PATH VMS_MEDIA_DIR=/data/media
RUN useradd --system --uid 10001 vms && mkdir -p /data/media && chown vms:vms /data/media
USER vms
EXPOSE 8000
# Behind Caddy: trust its X-Forwarded-* headers (the API port is not published).
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
