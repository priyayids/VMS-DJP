#!/usr/bin/env bash
# Old VMS (MySQL dump + image folder) -> a backup folder that `vms.ps1 restore` loads on the Windows server.
# Run on the office Linux PC (Docker and uv), from any folder:
#
#   deploy/legacy/migrate.sh --dump old.sql --images <old app>/public/images/visitor --out cutover [--base <backup>]
#
# --base  a fresh `vms.ps1 backup` folder from the new server: its users, kiosks, settings and visits are kept and the
#         old data is added. Without it the result holds ONLY the old data, and a restore removes the rest.
# Nothing on either server is touched. Steps, with the commands for the old VPS: deploy/legacy/README.md
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

DUMP='' IMAGES='' OUT='' BASE=''
while [ $# -gt 0 ]; do
  case "$1" in
    --dump) DUMP=${2:?}; shift 2 ;;
    --images) IMAGES=${2:?}; shift 2 ;;
    --out) OUT=${2:?}; shift 2 ;;
    --base) BASE=${2:?}; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
[ -f "$DUMP" ] || die "--dump: no such file '$DUMP'"
[ -d "$IMAGES" ] || die "--images: no such folder '$IMAGES'"
[ -n "$OUT" ] || die '--out is required'
[ ! -e "$OUT" ] || die "$OUT exists: choose a new folder"
tail -c 300 "$DUMP" | grep -q 'Dump completed' || die "$DUMP has no 'Dump completed' line: the dump was cut off"
if [ -n "$BASE" ]; then
  for f in db.dump media.tgz SHA256SUMS; do [ -f "$BASE/$f" ] || die "--base: $f missing in $BASE"; done
  # SHA256SUMS comes from Windows: CRLF lines, upper-case hashes
  (cd "$BASE" && tr -d '\r' < SHA256SUMS | sha256sum -c --quiet -) || die "--base: damaged copy (checksum mismatch)"
fi

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
DUMP=$(realpath "$DUMP"); IMAGES=$(realpath "$IMAGES")
umask 077   # everything below is personal data
mkdir -p "$OUT"; OUT=$(realpath "$OUT")
WORK=$(mktemp -d "$OUT.work.XXXXXX")   # beside the result: /tmp is often in memory, and images are large
PG="vms-migrate-$$"
DONE=''
cleanup() {
  docker rm -f "$PG" >/dev/null 2>&1 || true
  rm -rf "$WORK"
  [ -n "$DONE" ] || rm -rf "$OUT"   # a half-made cutover must never be restored
}
trap cleanup EXIT

say 'Starting a throwaway PostgreSQL (in memory)'
PW=$(openssl rand -hex 16)
docker run -d --rm --name "$PG" --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 \
  -e POSTGRES_USER=vms -e POSTGRES_PASSWORD="$PW" -e POSTGRES_DB=vms postgres:16-alpine >/dev/null
# over TCP: the image's first-start server listens on the socket only, and it stops again
until docker exec "$PG" pg_isready -q -h 127.0.0.1 -U vms -d vms; do
  docker inspect "$PG" >/dev/null 2>&1 || die 'PostgreSQL stopped while starting'
  sleep 1
done
docker exec "$PG" psql -qU vms -d vms -c 'CREATE ROLE vms_app LOGIN' # the dump grants rights to it
PORT=$(docker port "$PG" 5432/tcp | head -1 | sed 's/.*://')

mkdir "$WORK/media"
if [ -n "$BASE" ]; then
  say "Loading the new server's backup"
  docker exec -i "$PG" pg_restore -U vms -d vms --exit-on-error < "$BASE/db.dump"
  tar -xzf "$BASE/media.tgz" -C "$WORK/media"
fi

# Explicit URLs win over any .env; run from $WORK so a developer's .env is not read at all.
export VMS_DATABASE_URL="postgresql+psycopg://vms:$PW@127.0.0.1:$PORT/vms"
export VMS_MIGRATION_DATABASE_URL="$VMS_DATABASE_URL"
export VMS_MEDIA_DIR="$WORK/media" VMS_JWT_SECRET="$PW$PW"
cd "$WORK"
say 'Updating the schema'
uv run -q --project "$ROOT/backend" vms-admin migrate
say 'Importing the old data (all or nothing)'
uv run -q --project "$ROOT/backend" vms-import --dump "$DUMP" --media "$IMAGES" --report-dir "$OUT/import-report"

say 'Checking that every image in the database has its file'
docker exec "$PG" psql -U vms -d vms -Atc 'select storage_key from visitor_document' > keys
[ -s keys ] || die 'no images were imported: is --images the folder that holds one folder per visitor?'
while IFS= read -r k; do [ -f "$WORK/media/$k" ] || die "image file missing for a database row ($k)"; done < keys

say 'Writing the cutover folder'
docker exec "$PG" pg_dump -U vms -Fc vms > "$OUT/db.dump"
tar -czf "$OUT/media.tgz" -C "$WORK/media" .
(cd "$OUT" && sha256sum db.dump media.tgz > SHA256SUMS)
DONE=1
du -sh "$OUT"
[ -n "$BASE" ] || say 'WARNING: no --base: restoring this removes the users and kiosks made on the new server.'
say "Done. Copy $OUT to the server, then: .\\vms.ps1 restore <that folder>. Delete it afterwards (personal data)."
