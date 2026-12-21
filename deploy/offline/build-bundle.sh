#!/usr/bin/env bash
# Builds the offline install bundle for a site without internet. Run on a Linux PC WITH internet, Docker and Node:
#
#   deploy/offline/build-bundle.sh                 # everything -> dist/djp-vms-<version>-offline/
#   deploy/offline/build-bundle.sh --dry-run       # only checks that every download URL answers
#   deploy/offline/build-bundle.sh --skip-server --skip-kiosk-linux --skip-kiosk-windows
#   deploy/offline/build-bundle.sh --refresh       # existing bundle: new scripts, agent and API only, no downloads
#
# Copy the resulting folder (or its .tar) to a USB disk; the site installers find their files inside it
# (deploy/OFFLINE.md). Nothing here contains secrets: .env and kiosk tokens are created on site.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
VERSION=$(tr -d '[:space:]' < "$ROOT/VERSION")
OUT="$ROOT/dist/djp-vms-$VERSION-offline"

# Pinned downloads (update together with the release).
PYTHON_WIN=3.12.10  # last 3.12 release with a Windows installer
PYTHON_WIN_URL="https://www.python.org/ftp/python/$PYTHON_WIN/python-$PYTHON_WIN-amd64.exe"
PLUSTEK_URL="https://d3b63i9tvm4mo6.cloudfront.net/downloads/english/driver/MobileOfficeD600Plus_V6066_7L.zip"
USBDK_URL="https://github.com/daynix/UsbDk/releases/download/v1.00-22/UsbDk_1.0.22_x64.msi"
UV_VERSION=$(uv --version | awk '{print $2}')
UV_URL="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
UBUNTU_IMAGE=ubuntu:24.04  # kiosks: Ubuntu 24.04 LTS
CHROME_KEY_URL="https://dl.google.com/linux/linux_signing_key.pub"
# Windows server, native (deploy/server-windows/vms.ps1): Python from its NuGet zip, so nothing is registered in
# Windows and an update replaces the folder.
PY_NUGET_URL="https://api.nuget.org/v3-flatcontainer/python/$PYTHON_WIN/python.$PYTHON_WIN.nupkg"
PG_WIN=16.16-1
PG_WIN_URL="https://get.enterprisedb.com/postgresql/postgresql-$PG_WIN-windows-x64-binaries.zip"
CADDY=2.11.9
CADDY_URL="https://github.com/caddyserver/caddy/releases/download/v$CADDY/caddy_${CADDY}_windows_amd64.zip"
WINSW=2.15.0  # runs the API and Caddy as Windows services (MIT); the x64 build needs no .NET
WINSW_URL="https://github.com/winsw/winsw/releases/download/v$WINSW/WinSW-x64.exe"
VCREDIST_URL="https://aka.ms/vs/17/release/vc_redist.x64.exe"  # PostgreSQL and onnxruntime need it

REFRESH=0 DRY=0 SERVER=1 KLINUX=1 KWIN=1
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --refresh) REFRESH=1 SERVER=0 KLINUX=0 KWIN=0 ;;
    --skip-server|--skip-images) SERVER=0 ;;
    --skip-kiosk-linux) KLINUX=0 ;;
    --skip-kiosk-windows) KWIN=0 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
# Pinned downloads are kept in dist/.downloads: a rebuild only fetches what changed (file names carry the version,
# except vc_redist and WinSW: delete the folder to renew those).
CACHE="$ROOT/dist/.downloads"
fetch() {
  local c; c="$CACHE/$(basename "$2")"
  mkdir -p "$CACHE"
  [ -s "$c" ] || { curl -fsSL --retry 3 -o "$c.part" "$1" && mv "$c.part" "$c"; }
  cp "$c" "$2"
}

# Windows wheels (cp312, win_amd64) for a uv project: the lock's markers are evaluated for Windows here, since pip
# would evaluate them for this Linux machine instead.
win_wheels() {  # <uv project dir> <out dir>: writes <out>/requirements-windows.txt and <out>/wheels/
  mkdir -p "$2/wheels"
  (cd "$1" && uv export --frozen --no-dev --no-hashes --no-emit-project -q) | uv run -q --no-project --with packaging python -c "
import sys
from packaging.markers import Marker
env = {'sys_platform': 'win32', 'platform_system': 'Windows', 'os_name': 'nt', 'platform_machine': 'AMD64',
       'implementation_name': 'cpython', 'platform_python_implementation': 'CPython', 'python_version': '3.12',
       'python_full_version': '$PYTHON_WIN', 'extra': ''}
for line in sys.stdin:
    line = line.split('#')[0].strip()
    if not line or line.startswith('-'):
        continue
    req, _, marker = line.partition(';')
    if not marker.strip() or Marker(marker.strip()).evaluate(env):
        print(req.strip())
" > "$2/requirements-windows.txt"
  uv run -q --no-project --with pip python -m pip download -q --no-deps --only-binary=:all: --platform win_amd64 \
    --python-version 3.12 --implementation cp -r "$2/requirements-windows.txt" -d "$2/wheels"
}

if [ "$DRY" = 1 ]; then
  say "Checking downloads for $VERSION"
  fail=0
  for u in "$PYTHON_WIN_URL" "$PLUSTEK_URL" "$UV_URL" "$CHROME_KEY_URL" "$PY_NUGET_URL" "$PG_WIN_URL" "$CADDY_URL" \
    "$WINSW_URL" "$VCREDIST_URL"; do
    if curl -sfIL --max-time 20 -o /dev/null "$u"; then echo "  ok    $u"; else echo "  FAIL  $u"; fail=1; fi
  done
  exit $fail
fi

[ "$KLINUX" = 0 ] || command -v docker >/dev/null || die "Docker is needed to collect the Ubuntu kiosk packages"
say "Bundle $VERSION -> $OUT"
[ "$REFRESH" = 1 ] || rm -rf "$OUT"
mkdir -p "$OUT"

# --- What the site needs: scripts and the scanner agent. The backend goes in compiled (below) and the web app built:
# no server source, no .git, no dev data, no secrets. --delete leaves the excluded offline/ folders alone. ----------
[ "$REFRESH" = 0 ] || rm -rf "$OUT"/{backend,frontend,docs,README.md,CHANGELOG.md}  # bundles built before 2026-12-20
rsync -a --delete --delete-excluded --exclude __pycache__ --exclude .venv --exclude .pytest_cache --exclude .ruff_cache \
  --exclude captures --exclude samples --exclude out --exclude tests \
  --filter 'protect /deploy/*/offline/' --filter 'protect /SHA256SUMS' --exclude '/deploy/*/offline/' \
  --exclude '/deploy/README.md' --exclude '/deploy/server-windows/README.md' --exclude '/deploy/server-windows/*.yml' \
  --exclude '/deploy/server-windows/*.Dockerfile' --exclude '/deploy/server-windows/db-init/' --exclude '/deploy/server-windows/.env' \
  --exclude '/deploy/server-windows/logs/' --exclude '/deploy/server-windows/reports/' --exclude '/deploy/server-windows/runtime/' \
  --include '/VERSION' --include '/agent/***' --include '/deploy/' --include '/deploy/*.md' --include '/deploy/*.sh' \
  --include '/deploy/server-windows/***' --include '/deploy/kiosk-linux/***' --include '/deploy/kiosk-windows/***' --exclude '*' \
  "$ROOT/" "$OUT/"

# The API as Python 3.12 bytecode, without its source. It hides the code, it does not protect it: bytecode can be read back.
B="$OUT/deploy/server-windows/offline/backend"
say "The API, compiled"
rm -rf "$B" && mkdir -p "$B"
rsync -a --exclude __pycache__ "$ROOT/backend/app" "$ROOT/backend/migrations" "$ROOT/backend/alembic.ini" "$B/"
uv run -q --no-project --python 3.12 python -m compileall -q -b --invalidation-mode unchecked-hash -s "$B" "$B"
find "$B" -name '*.py' -delete

# --- Windows server, native (vms.ps1 install finds these in deploy/server-windows/offline) ---------------------
if [ "$SERVER" = 1 ]; then
  S="$OUT/deploy/server-windows/offline"
  mkdir -p "$S"
  say "Windows server: PostgreSQL $PG_WIN, Python $PYTHON_WIN, Caddy $CADDY, WinSW $WINSW, VC++ runtime"
  fetch "$PG_WIN_URL" "$S/postgresql-$PG_WIN-windows-x64-binaries.zip"
  fetch "$PY_NUGET_URL" "$S/python-$PYTHON_WIN.nupkg"
  fetch "$CADDY_URL" "$S/caddy_${CADDY}_windows_amd64.zip"
  fetch "$WINSW_URL" "$S/WinSW-x64.exe"
  fetch "$VCREDIST_URL" "$S/vc_redist.x64.exe"
  say "Windows server: the API's wheels for Windows (cp312, win_amd64)"
  win_wheels "$ROOT/backend" "$S"
  say "Windows server: the web app"
  (cd "$ROOT/frontend" && npm ci --silent && VITE_AGENT_URL=http://127.0.0.1:8765 npm run -s build)
  cp -r "$ROOT/frontend/dist" "$S/web"
fi

# Ubuntu 24.04 packages with all dependencies, as a local apt repository (Packages.gz).
apt_repo() {  # <out dir> <extra repo setup> <packages...>
  local dir=$1 setup=$2; shift 2
  mkdir -p "$dir"
  docker run --rm -v "$dir:/out" "$UBUNTU_IMAGE" bash -euc "
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq curl gnupg ca-certificates dpkg-dev >/dev/null
    $setup
    apt-get update -qq
    # The full dependency closure, also of what this build container happens to have installed (curl, gnupg...):
    # the site's apt then takes only what its system lacks.
    cd /out
    apt-cache depends --recurse --no-recommends --no-suggests --no-conflicts --no-breaks --no-replaces --no-enhances \
      $* | grep -E '^[a-z0-9]' | sort -u | xargs apt-cache show --no-all-versions 2>/dev/null | sed -n 's/^Package: //p' \
      | sort -u | xargs apt-get download -qq 2>/dev/null
    dpkg-scanpackages -m . /dev/null 2>/dev/null | gzip -9 > Packages.gz
    chown -R $(id -u):$(id -g) /out"
}

# --- Linux kiosk (Ubuntu 24.04) -------------------------------------------------------------------------------
if [ "$KLINUX" = 1 ]; then
  K="$OUT/deploy/kiosk-linux/offline"
  say "Linux kiosk: packages and Google Chrome"
  apt_repo "$K/debs" "curl -fsSL $CHROME_KEY_URL | gpg --dearmor -o /usr/share/keyrings/google.gpg
    echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/google.gpg] https://dl.google.com/linux/chrome/deb/ stable main' \
      > /etc/apt/sources.list.d/google-chrome.list" \
    curl ca-certificates libnss3-tools libusb-1.0-0 rsync openssl google-chrome-stable
  say "Linux kiosk: uv $UV_VERSION and the agent's wheels"
  fetch "$UV_URL" "/tmp/uv-$UV_VERSION.tgz" && tar -xzf "/tmp/uv-$UV_VERSION.tgz" -C /tmp && install -m 755 /tmp/uv-x86_64-unknown-linux-gnu/uv "$K/uv"
  mkdir -p "$K/uv-cache"
  # The cache is filled on the same Ubuntu and Python as the kiosk, so `uv sync --offline` finds every wheel.
  docker run --rm -v "$ROOT/agent:/src:ro" -v "$K:/k" "$UBUNTU_IMAGE" bash -euc "
    apt-get update -qq && apt-get install -y -qq python3.12 python3.12-venv >/dev/null
    cp -r /src /tmp/agent && rm -rf /tmp/agent/.venv
    cd /tmp/agent && UV_CACHE_DIR=/k/uv-cache UV_PYTHON_DOWNLOADS=never /k/uv sync --frozen --no-dev -q --python python3.12
    chown -R $(id -u):$(id -g) /k/uv-cache"
fi

# --- Windows kiosk --------------------------------------------------------------------------------------------
if [ "$KWIN" = 1 ]; then
  W="$OUT/deploy/kiosk-windows/offline"
  mkdir -p "$W/plustek"
  say "Windows kiosk: Python $PYTHON_WIN, Plustek driver"
  fetch "$PYTHON_WIN_URL" "$W/python-$PYTHON_WIN-amd64.exe"
  fetch "$PLUSTEK_URL" "$W/plustek/$(basename "$PLUSTEK_URL")"
  fetch "$USBDK_URL" "$W/$(basename "$USBDK_URL")"  # replay driver's USB access (install.ps1)
  say "Windows kiosk: the agent's wheels for Windows (cp312, win_amd64)"
  win_wheels "$ROOT/agent" "$W"
fi

# --- Checksums ------------------------------------------------------------------------------------------------
say "Checksums"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
du -sh "$OUT"
say "Done: $OUT  (copy it to the site; verify with: sha256sum -c SHA256SUMS)"
