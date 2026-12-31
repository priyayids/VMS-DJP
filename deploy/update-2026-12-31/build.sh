#!/usr/bin/env bash
# Builds the 2026-12-31 update artifacts for the Windows native server (deploy/server-windows).
# Run from the repo root on the build machine:  deploy/update-2026-12-31/build.sh
# Output: deploy/update-2026-12-31/artifact/{backend,web,vms.ps1,manifest.txt,SHA256SUMS}
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
VERSION=$(tr -d '[:space:]' < "$ROOT/VERSION")
OUT="$HERE/artifact"
HEAD=$(ls "$ROOT/backend/migrations/versions"/[0-9]*.py | sort | tail -1 | xargs basename | cut -d_ -f1)

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

say "Building the 2026-12-31 update (version $VERSION, schema head $HEAD)"
rm -rf "$OUT/backend" "$OUT/web" "$OUT/vms.ps1" "$OUT/manifest.txt" "$OUT/SHA256SUMS"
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

say "Writing manifest and checksums"
{
  echo "patch=2026-12-31"
  echo "version=$VERSION"
  echo "commit=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  echo "dirty=$(if [ -n "$(git -C "$ROOT" status --porcelain -- backend frontend 2>/dev/null)" ]; then echo yes; else echo no; fi)"
  echo "alembic_head=$HEAD"
  echo "built_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/manifest.txt"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)

say "Done: $OUT"
du -sh "$OUT"
