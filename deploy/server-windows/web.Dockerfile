# Kiosk + admin UI behind Caddy (TLS, /api proxy). Build from the repo root: docker build -f deploy/server-windows/web.Dockerfile .
FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci
COPY frontend/ ./
ARG VITE_AGENT_URL=http://127.0.0.1:8765
# Demo builds only: "user:password" shown as login placeholders. Empty (production) shows nothing.
ARG VITE_DEMO_LOGIN=
RUN npm run build

FROM caddy:2-alpine
COPY deploy/server-windows/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/dist /srv
