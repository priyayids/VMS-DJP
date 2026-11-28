#!/usr/bin/env bash
# Builds the offline install bundle for a site without internet. Run on a Linux PC WITH internet and Docker:
#
#   deploy/offline/build-bundle.sh                 # everything -> dist/djp-vms-<version>-offline/
#   deploy/offline/build-bundle.sh --dry-run       # only checks that every download URL answers
#   deploy/offline/build-bundle.sh --skip-images --skip-kiosk-linux --skip-kiosk-windows --skip-docker-kit
#   ... --with-docker-desktop   adds Docker Desktop + the WSL package (Windows 10/11, Server 2022; licence: OFFLINE.md)
#   ... --with-ubuntu-iso       adds the Ubuntu 24.04 Server ISO for a Hyper-V VM (servers without Docker Desktop)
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
UV_VERSION=$(uv --version | awk '{print $2}')
UV_URL="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
UBUNTU_IMAGE=ubuntu:24.04  # kiosks and the Docker VM: Ubuntu 24.04 LTS
CHROME_KEY_URL="https://dl.google.com/linux/linux_signing_key.pub"
DOCKER_KEY_URL="https://download.docker.com/linux/ubuntu/gpg"
DESKTOP_URL="https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe"
UBUNTU_RELEASES="https://releases.ubuntu.com/24.04"

DRY=0 IMAGES=1 KLINUX=1 KWIN=1 DOCKERKIT=1 DESKTOP=0 ISO=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --skip-images) IMAGES=0 ;;
    --skip-kiosk-linux) KLINUX=0 ;;
    --skip-kiosk-windows) KWIN=0 ;;
    --skip-docker-kit) DOCKERKIT=0 ;;
    --with-docker-desktop) DESKTOP=1 ;;
    --with-ubuntu-iso) ISO=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }
wsl_msi_url() {
  curl -fsSL https://api.github.com/repos/microsoft/WSL/releases/latest | grep -o 'https://[^"]*x64\.msi' | head -1
}
ubuntu_iso() { curl -fsSL "$UBUNTU_RELEASES/SHA256SUMS" | grep -o 'ubuntu-24\.04[.0-9]*-live-server-amd64\.iso' | tail -1; }

if [ "$DRY" = 1 ]; then
  say "Checking downloads for $VERSION"
  fail=0
  for u in "$PYTHON_WIN_URL" "$PLUSTEK_URL" "$UV_URL" "$CHROME_KEY_URL" "$DOCKER_KEY_URL" "$DESKTOP_URL" \
    "$(wsl_msi_url)" "$UBUNTU_RELEASES/$(ubuntu_iso)"; do
    if curl -sfIL --max-time 20 -o /dev/null "$u"; then echo "  ok    $u"; else echo "  FAIL  $u"; fail=1; fi
  done
  exit $fail
fi

command -v docker >/dev/null || die "Docker is needed to build the images and collect the Ubuntu packages"
say "Bundle $VERSION -> $OUT"
rm -rf "$OUT"
mkdir -p "$OUT"

# --- Sources the site needs (no .git, no dev data, no secrets) -------------------------------------------------
rsync -a --exclude .git --exclude dist --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .pytest_cache --exclude .ruff_cache --exclude media --exclude captures --exclude samples --exclude out \
  --exclude 'deploy/server-windows/.env' --exclude 'deploy/server-windows/logs' --exclude 'deploy/server-windows/reports' \
  --exclude 'deploy/server-windows/legacy' --exclude 'deploy/dev' --exclude 'docs/superpowers' --exclude mockup \
  --include 'VERSION' --include 'README.md' --include 'CHANGELOG.md' --include 'docs/***' --include 'agent/***' \
  --include 'deploy/***' --include 'backend/***' --include 'frontend/***' --exclude '*' \
  "$ROOT/" "$OUT/"

# --- Server images ------------------------------------------------------------------------------------------
if [ "$IMAGES" = 1 ]; then
  say "Building the server images"
  export VMS_VERSION=$VERSION VMS_JWT_SECRET=build-only-not-a-secret-0000000000 POSTGRES_PASSWORD=x VMS_APP_DB_PASSWORD=x
  # The API image's build: section sits on `migrate` (api and migrate share the image): build that one.
  docker compose -f "$ROOT/deploy/server-windows/compose.yml" build migrate web
  docker image inspect "djp-vms-api:$VERSION" "djp-vms-web:$VERSION" >/dev/null || die "images for $VERSION missing"
  docker pull -q postgres:16-alpine
  mkdir -p "$OUT/deploy/server-windows/images"
  say "Saving images (a few minutes)"
  docker save "djp-vms-api:$VERSION" "djp-vms-web:$VERSION" postgres:16-alpine | gzip -1 \
    > "$OUT/deploy/server-windows/images/djp-vms-$VERSION.tar.gz"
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
  fetch "$UV_URL" /tmp/uv.tgz && tar -xzf /tmp/uv.tgz -C /tmp && install -m 755 /tmp/uv-x86_64-unknown-linux-gnu/uv "$K/uv"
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
  mkdir -p "$W/wheels" "$W/plustek"
  say "Windows kiosk: Python $PYTHON_WIN, Plustek driver"
  fetch "$PYTHON_WIN_URL" "$W/python-$PYTHON_WIN-amd64.exe"
  fetch "$PLUSTEK_URL" "$W/plustek/$(basename "$PLUSTEK_URL")"
  say "Windows kiosk: the agent's wheels for Windows (cp312, win_amd64)"
  # The lock's markers are evaluated for Windows here: pip would evaluate them for this Linux machine instead.
  (cd "$ROOT/agent" && uv export --frozen --no-dev --no-hashes --no-emit-project -q) | uv run -q --no-project --with packaging python -c "
import sys
from packaging.markers import Marker
env = {'sys_platform': 'win32', 'platform_system': 'Windows', 'os_name': 'nt', 'platform_machine': 'AMD64',
       'implementation_name': 'cpython', 'platform_python_implementation': 'CPython', 'python_version': '3.12',
       'python_full_version': '3.12.10', 'extra': ''}
for line in sys.stdin:
    line = line.split('#')[0].strip()
    if not line or line.startswith('-'):
        continue
    req, _, marker = line.partition(';')
    if not marker.strip() or Marker(marker.strip()).evaluate(env):
        print(req.strip())
" > "$W/requirements-windows.txt"
  uv run -q --no-project --with pip python -m pip download -q --no-deps --only-binary=:all: --platform win_amd64 \
    --python-version 3.12 --implementation cp -r "$W/requirements-windows.txt" -d "$W/wheels"
fi

# --- Docker Engine kit for an Ubuntu 24.04 VM (servers without Docker Desktop, deploy/OFFLINE.md) -------------
if [ "$DOCKERKIT" = 1 ]; then
  say "Docker Engine packages for an Ubuntu 24.04 server VM"
  apt_repo "$OUT/deploy/docker-kit/debs" "install -m 0755 -d /etc/apt/keyrings
    curl -fsSL $DOCKER_KEY_URL -o /etc/apt/keyrings/docker.asc
    echo 'deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable' \
      > /etc/apt/sources.list.d/docker.list" \
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

# --- Optional: Docker itself -------------------------------------------------------------------------------
if [ "$DESKTOP" = 1 ]; then
  say "Docker Desktop and the WSL package"
  mkdir -p "$OUT/deploy/docker-kit/windows"
  fetch "$DESKTOP_URL" "$OUT/deploy/docker-kit/windows/Docker Desktop Installer.exe"
  u=$(wsl_msi_url) && fetch "$u" "$OUT/deploy/docker-kit/windows/$(basename "$u")"
fi
if [ "$ISO" = 1 ]; then
  iso=$(ubuntu_iso)
  say "Ubuntu Server ISO ($iso)"
  mkdir -p "$OUT/deploy/docker-kit"
  fetch "$UBUNTU_RELEASES/$iso" "$OUT/deploy/docker-kit/$iso"
fi

# --- Checksums ------------------------------------------------------------------------------------------------
say "Checksums"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
du -sh "$OUT"
say "Done: $OUT  (copy it to the site; verify with: sha256sum -c SHA256SUMS)"
