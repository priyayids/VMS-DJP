#!/usr/bin/env bash
# Builds the 2026-12-31 update artifacts for the Windows native server (deploy/server-windows).
# Run from the repo root on the build machine:  deploy/update-2026-12-31/build.sh [--legacy <collected folder>]
# Output: deploy/update-2026-12-31/artifact/{backend,web,vms.ps1,manifest.txt,SHA256SUMS}
# --legacy: the folder deploy/legacy/collect-old.cmd made on the old server (old.sql + images/visitor). Adds
#   artifact/legacy/ (the old tables as a PostgreSQL schema + the photos); apply-update.ps1 then clears the server's
#   test data and imports the old data. Personal data: artifact/ is git-ignored; delete it after the deploy.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
VERSION=$(tr -d '[:space:]' < "$ROOT/VERSION")
OUT="$HERE/artifact"
HEAD=$(ls "$ROOT/backend/migrations/versions"/[0-9]*.py | sort | tail -1 | xargs basename | cut -d_ -f1)

LEGACY=''
while [ $# -gt 0 ]; do
  case "$1" in
    --legacy) LEGACY=${2:?}; shift 2 ;;
    *) printf 'unknown option %s\n' "$1" >&2; exit 1 ;;
  esac
done

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

say "Building the 2026-12-31 update (version $VERSION, schema head $HEAD)"
rm -rf "$OUT/backend" "$OUT/web" "$OUT/vms.ps1" "$OUT/manifest.txt" "$OUT/SHA256SUMS" "$OUT/legacy"
mkdir -p "$OUT"

# The API as Python 3.12 bytecode, without its source: same method as deploy/offline/build-bundle.sh.
B="$OUT/backend"
say "Compiling the API"
mkdir -p "$B"
rsync -a --exclude __pycache__ "$ROOT/backend/app" "$ROOT/backend/migrations" "$ROOT/backend/alembic.ini" "$B/"
uv run -q --no-project --python 3.12 python -m compileall -q -b --invalidation-mode unchecked-hash -s "$B" "$B"
find "$B" -name '*.py' -delete
[ -f "$B/app/main.pyc" ] || die "backend compilation did not produce app/main.pyc"

# The web app with the same default agent URL as the offline bundle.
say "Building the web app"
(cd "$ROOT/frontend" && npm ci --silent && VITE_AGENT_URL=http://127.0.0.1:8765 npm run -s build)
cp -r "$ROOT/frontend/dist" "$OUT/web"
[ -f "$OUT/web/index.html" ] || die "web build did not produce index.html"

cp "$ROOT/deploy/server-windows/vms.ps1" "$OUT/vms.ps1"
[ "$HEAD" = 0019 ] || die "schema head is $HEAD; apply-update.ps1 is written for 0017 -> 0019"

# The kiosk update: the agent code as install.ps1 copies it, and the hostname script.
say "Kiosk update"
K="$HERE/kiosk"
rm -rf "$K/agent" "$K/set-hostname.ps1"
rsync -a --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .ruff_cache --exclude tests --exclude driver_linux "$ROOT/agent/" "$K/agent/"
cp "$ROOT/deploy/kiosk-windows/set-hostname.ps1" "$K/"

if [ -n "$LEGACY" ]; then
  [ -f "$LEGACY/old.sql" ] && [ -d "$LEGACY/images/visitor" ] || die "--legacy: no old.sql and images/visitor in $LEGACY"
  tail -c 300 "$LEGACY/old.sql" | grep -q 'Dump completed' || die "--legacy: $LEGACY/old.sql was cut off"
  if [ -f "$LEGACY/SHA256SUMS" ]; then (cd "$LEGACY" && sha256sum -c --quiet SHA256SUMS) || die "--legacy: damaged copy"; fi
  say "Old VMS data: converting $LEGACY/old.sql to a PostgreSQL schema"
  L="$OUT/legacy"
  (umask 077; mkdir -p "$L")
  PG="vms-build-legacy-$$"; PW=$(openssl rand -hex 16)
  trap 'docker rm -f "$PG" >/dev/null 2>&1 || true' EXIT
  # postgres 16: the server's pg_restore (16.x) must not be older than this pg_dump
  docker run -d --rm --name "$PG" --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 \
    -e POSTGRES_USER=vms -e POSTGRES_PASSWORD="$PW" -e POSTGRES_DB=vms postgres:16-alpine >/dev/null
  until docker exec "$PG" pg_isready -q -h 127.0.0.1 -U vms -d vms; do sleep 1; done
  docker exec "$PG" psql -qU vms -d vms -c 'CREATE ROLE vms_app LOGIN'
  PORT=$(docker port "$PG" 5432/tcp | head -1 | sed 's/.*://')
  URL="postgresql+psycopg://vms:$PW@127.0.0.1:$PORT/vms"
  uv run -q --project "$ROOT/backend" python -m app.legacy.to_pg --dump "$(realpath "$LEGACY/old.sql")" --pg-url "$URL" --schema legacy > "$L/source-rows.txt"
  docker exec "$PG" pg_dump -U vms -d vms -Fc -n legacy --no-owner > "$L/legacy.dump"
  # The same import the server runs, on an empty database at the new schema, rolled back: it must reconcile here.
  say "Old VMS data: trial import (rolled back)"
  WORK=$(mktemp -d)
  (cd "$WORK" && VMS_DATABASE_URL="$URL" VMS_MIGRATION_DATABASE_URL="$URL" VMS_MEDIA_DIR="$WORK/media" VMS_JWT_SECRET="$PW$PW" \
    uv run -q --project "$ROOT/backend" vms-admin migrate >/dev/null &&
   cd "$WORK" && VMS_DATABASE_URL="$URL" VMS_MIGRATION_DATABASE_URL="$URL" VMS_MEDIA_DIR="$WORK/media" VMS_JWT_SECRET="$PW$PW" \
    uv run -q --project "$ROOT/backend" vms-import --source-schema legacy --media "$(realpath "$LEGACY/images/visitor")" \
      --clear-transactions --dry-run --report-dir "$WORK/report" > /dev/null) || die "trial import failed"
  cp "$WORK/report/summary.md" "$L/trial-import.md"
  rm -rf "$WORK"
  docker rm -f "$PG" >/dev/null; trap - EXIT
  say "Old VMS data: copying the visitor photos"
  cp -r "$LEGACY/images" "$L/images"
  cp "$LEGACY/manifest.txt" "$L/collected-manifest.txt" 2>/dev/null || true
  cat "$L/trial-import.md"
fi

say "Writing manifest and checksums"
{
  echo "patch=2026-12-31"
  echo "version=$VERSION"
  echo "commit=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  echo "dirty=$(if [ -n "$(git -C "$ROOT" status --porcelain -- backend frontend 2>/dev/null)" ]; then echo yes; else echo no; fi)"
  echo "alembic_head=$HEAD"
  echo "built_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "legacy=$(if [ -n "$LEGACY" ]; then echo yes; else echo no; fi)"
} > "$OUT/manifest.txt"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)

say "Done: $OUT"
du -sh "$OUT"
