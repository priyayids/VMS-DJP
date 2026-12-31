#!/usr/bin/env bash
# Builds the visitor_code update artifacts for the Windows native server (deploy/server-windows).
# Run from the repo root on the build machine:  deploy/update-visitor-code/build.sh
# Output: deploy/update-visitor-code/artifact/{backend,web,manifest.txt,SHA256SUMS}
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
VERSION=$(tr -d '[:space:]' < "$ROOT/VERSION")
OUT="$HERE/artifact"
HEAD=$(ls "$ROOT/backend/migrations/versions"/[0-9]*.py | sort | tail -1 | xargs basename | cut -d_ -f1)

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

say "Building visitor_code update (version $VERSION, schema head $HEAD)"
rm -rf "$OUT/backend" "$OUT/web" "$OUT/manifest.txt" "$OUT/SHA256SUMS"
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

say "Writing manifest and checksums"
{
  echo "patch=visitor-code"
  echo "version=$VERSION"
  echo "commit=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  echo "dirty=$(if [ -n "$(git -C "$ROOT" status --porcelain -- backend frontend 2>/dev/null)" ]; then echo yes; else echo no; fi)"
  echo "alembic_head=$HEAD"
  echo "built_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/manifest.txt"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)

say "Done: $OUT"
du -sh "$OUT"
