#!/usr/bin/env bash
# DJP VMS kiosk installer for Debian/Ubuntu. Safe to run again (update, or change server/token).
#
#   sudo ./install.sh                                    # asks for everything, finds the server on the LAN
#   sudo ./install.sh --server https://10.10.1.20 --token kiosk_xxx --user kiosk --ca-sha256 <from the server installer>
#
# Installs: the scanner agent as a systemd service (starts at boot), the server's CA root, Chrome policies,
# the kiosk launcher (/opt/vms/kiosk/open-kiosk.sh) with a desktop icon and autostart at login.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
AGENT_SRC=$(cd "$HERE/../../agent" && pwd)
CONF=/etc/vms-kiosk.conf
PREFIX=/opt/vms
AGENT_USER=vms-agent

say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mWARNING: %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run with sudo: sudo $0 $*"

SERVER="" TOKEN="" KIOSK_USER="" CA_SHA256=""
# Re-runs keep the previous answers.
# shellcheck disable=SC1090
[ -f "$CONF" ] && { . "$CONF"; SERVER=${VMS_SERVER:-}; TOKEN=${VMS_KIOSK_TOKEN:-}; KIOSK_USER=${VMS_KIOSK_USER:-}; }
while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER=$2; shift 2 ;;
    --token) TOKEN=$2; shift 2 ;;
    --user) KIOSK_USER=$2; shift 2 ;;
    --ca-sha256) CA_SHA256=$2; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) die "unknown option $1 (see --help)" ;;
  esac
done

KIOSK_USER=${KIOSK_USER:-${SUDO_USER:-}}
[ -n "$KIOSK_USER" ] && [ "$KIOSK_USER" != root ] || die "pass --user <desktop login user of this kiosk>"
id "$KIOSK_USER" >/dev/null 2>&1 || die "user $KIOSK_USER does not exist"
KIOSK_HOME=$(getent passwd "$KIOSK_USER" | cut -d: -f6)
as_user() { sudo -u "$KIOSK_USER" -H "$@"; }

say "Installing packages"
PKGS="curl ca-certificates libnss3-tools libusb-1.0-0 rsync openssl"
OFFLINE=$HERE/offline  # made by deploy/offline/build-bundle.sh: local apt repo, uv, wheel cache (Ubuntu 24.04)
if [ -d "$OFFLINE/debs" ]; then
  # A local repo, not dpkg -i: apt still resolves against what is installed and never downgrades anything.
  # Own source list and package lists: apt must not see the online Ubuntu lists, or it wants their newer versions.
  APT_DIR=$(mktemp -d)
  mkdir -p "$APT_DIR/parts" "$APT_DIR/lists/partial"  # lists apart from the source file: update cleans its dir
  echo "deb [trusted=yes] file:$OFFLINE/debs ./" > "$APT_DIR/sources.list"
  APT_OPTS=(-o Dir::Etc::sourcelist="$APT_DIR/sources.list" -o Dir::Etc::sourceparts="$APT_DIR/parts"
    -o Dir::State::Lists="$APT_DIR/lists")
  apt-get update -qq "${APT_OPTS[@]}"
  command -v google-chrome-stable >/dev/null || PKGS="$PKGS google-chrome-stable"
  # shellcheck disable=SC2086
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${APT_OPTS[@]}" $PKGS >/dev/null
  rm -rf "$APT_DIR"
else
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $PKGS >/dev/null
fi

BROWSER=""
for b in google-chrome-stable google-chrome chromium chromium-browser; do
  command -v "$b" >/dev/null && { BROWSER=$(command -v "$b"); break; }
done
[ -n "$BROWSER" ] || die "install Google Chrome (recommended) or Chromium first, then run this again"

# --- Server -----------------------------------------------------------------------------------------------
discover() {
  # shortcut: scans only the /24 around each local IPv4 address; pass --server on larger or routed networks.
  local net prefix
  for net in $(ip -4 -o addr show scope global | awk '{print $4}'); do
    prefix=$(echo "${net%/*}" | cut -d. -f1-3)
    seq 1 254 | xargs -P 64 -I{} sh -c \
      "curl -sk --max-time 2 https://$prefix.{}/api/version 2>/dev/null | grep -q schema_revision && echo https://$prefix.{}"
  done | sort -u
}

if [ -z "$SERVER" ]; then
  say "Looking for the VMS server on the local network (about 10 s)"
  mapfile -t FOUND < <(discover)
  if [ ${#FOUND[@]} -eq 1 ]; then
    read -rp "Found ${FOUND[0]}. Use it? [Y/n] " a
    [[ "$a" =~ ^[Nn] ]] || SERVER=${FOUND[0]}
  elif [ ${#FOUND[@]} -gt 1 ]; then
    printf '  %s\n' "${FOUND[@]}"
  else
    warn "no server found automatically"
  fi
  [ -n "$SERVER" ] || read -rp "Server address (e.g. https://vms.djp.local or https://10.10.1.20): " SERVER
fi
[[ "$SERVER" =~ ^https?:// ]] || SERVER="https://$SERVER"
SERVER=${SERVER%/}
curl -sk --max-time 5 "$SERVER/api/version" | grep -q schema_revision || die "no VMS server answers at $SERVER"

say "Trusting the server's certificate authority"
CA=/usr/local/share/ca-certificates/djp-vms-root.crt
TMP_CA=$(mktemp)
# Fetched unverified (it is what makes verification possible), so the operator compares the fingerprint with the one
# the server installer printed; --ca-sha256 makes that check automatic.
if curl -sfk --max-time 5 "$SERVER/vms-root.crt" -o "$TMP_CA" && grep -q 'BEGIN CERTIFICATE' "$TMP_CA"; then
  FP=$(openssl x509 -in "$TMP_CA" -noout -fingerprint -sha256 | cut -d= -f2 | tr -d :)
  echo "  CA SHA-256: $FP"
  if [ -n "$CA_SHA256" ]; then
    [ "${FP^^}" = "$(echo "${CA_SHA256^^}" | tr -d ': ')" ] || die "CA fingerprint does not match --ca-sha256: not trusting $SERVER"
  else
    read -rp "  Same as 'CA SHA-256' printed by the server installer? [y/N] " a
    [[ "$a" =~ ^[Yy] ]] || die "fingerprint not confirmed: not trusting $SERVER"
  fi
  install -m 644 "$TMP_CA" "$CA"
  update-ca-certificates >/dev/null 2>&1
  # Chrome on Linux reads the user's NSS database, not the system store. Snap Chromium has its own copy.
  for db in "$KIOSK_HOME/.pki/nssdb" "$KIOSK_HOME/snap/chromium/current/.pki/nssdb"; do
    case "$db" in *snap*) [ -d "$KIOSK_HOME/snap/chromium" ] || continue ;; esac
    as_user mkdir -p "$db"
    [ -f "$db/cert9.db" ] || as_user certutil -N -d "sql:$db" --empty-password
    as_user certutil -A -d "sql:$db" -t "C,," -n "DJP VMS root" -i "$CA"
  done
else
  warn "the server does not publish /vms-root.crt (real certificate?): using the system trust store"
fi
rm -f "$TMP_CA"
# From here on every call to the server is verified: the token never goes over an unverified connection.
curl -sf --max-time 5 "$SERVER/api/version" >/dev/null \
  || die "the certificate does not cover $SERVER: add this name/IP to VMS_SITE_ADDRESS on the server (IP: VMS_DEFAULT_SNI), restart it, run this again"

# --- Token ------------------------------------------------------------------------------------------------
while :; do
  [ -n "$TOKEN" ] || read -rp "Kiosk token (from the server: .\\vms.ps1 add-kiosk \"<name>\"): " TOKEN
  code=$(curl -s -o /dev/null -w '%{http_code}' -H "X-Kiosk-Token: $TOKEN" "$SERVER/api/v1/kiosk/options")
  [ "$code" = 200 ] && break
  warn "the server rejects this token (HTTP $code)"; TOKEN=""
done

install -m 640 -o root -g "$(id -gn "$KIOSK_USER")" /dev/null "$CONF"
cat > "$CONF" <<EOF
# DJP VMS kiosk settings (written by deploy/kiosk-linux/install.sh). Re-run the installer to change them.
VMS_SERVER=$SERVER
VMS_KIOSK_TOKEN=$TOKEN
VMS_KIOSK_USER=$KIOSK_USER
VMS_BROWSER=$BROWSER
EOF

# --- Scanner agent ----------------------------------------------------------------------------------------
say "Installing the scanner agent"
if [ -x "$OFFLINE/uv" ]; then
  install -m 755 "$OFFLINE/uv" /usr/local/bin/uv
elif ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh >/dev/null
fi
mkdir -p "$PREFIX"
rsync -a --delete --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .ruff_cache --exclude tests \
  "$AGENT_SRC/" "$PREFIX/agent/"
# Python lives under /opt/vms (not /root), so the service user can run it.
if [ -d "$OFFLINE/uv-cache" ]; then
  # Offline: wheels from the bundle's cache, the system Python 3.12 (Ubuntu 24.04), no downloads at all.
  command -v python3.12 >/dev/null || die "offline install needs Ubuntu 24.04 (python3.12); this system has none"
  rsync -a "$OFFLINE/uv-cache/" /var/cache/vms-uv/
  (cd "$PREFIX/agent" && UV_CACHE_DIR=/var/cache/vms-uv UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never \
    uv sync --frozen --no-dev -q --python python3.12)
else
  (cd "$PREFIX/agent" && UV_PYTHON_INSTALL_DIR=$PREFIX/python UV_CACHE_DIR=/var/cache/vms-uv uv sync --frozen --no-dev -q)
fi

groupadd -f scanner
id "$AGENT_USER" >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin "$AGENT_USER"
usermod -aG scanner "$AGENT_USER"
install -m 644 "$PREFIX/agent/driver_linux/99-plustek-d600plus.rules" /etc/udev/rules.d/
udevadm control --reload && udevadm trigger

ORIGIN=$(echo "$SERVER" | sed -E 's#^(https?://[^/]+).*#\1#')
cat > /etc/systemd/system/vms-agent.service <<EOF
[Unit]
Description=DJP VMS scanner agent (Plustek D600 Plus)
After=network.target

[Service]
User=$AGENT_USER
Group=scanner
WorkingDirectory=$PREFIX/agent
Environment=VMS_AGENT_ALLOWED_ORIGINS=$ORIGIN
ExecStart=$PREFIX/agent/.venv/bin/vms-agent
Restart=always
RestartSec=3
NoNewPrivileges=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable vms-agent >/dev/null 2>&1
systemctl restart vms-agent

# --- Browser policies -------------------------------------------------------------------------------------
say "Setting browser policies"
for d in /etc/opt/chrome/policies/managed /etc/chromium/policies/managed /etc/chromium-browser/policies/managed; do
  mkdir -p "$d"
  cat > "$d/djp-vms-kiosk.json" <<EOF
{
  "VideoCaptureAllowedUrls": ["$ORIGIN"],
  "LocalNetworkAccessAllowedForUrls": ["$ORIGIN"],
  "InsecurePrivateNetworkRequestsAllowedForUrls": ["$ORIGIN"],
  "TranslateEnabled": false,
  "PasswordManagerEnabled": false
}
EOF
done

# --- Launcher ---------------------------------------------------------------------------------------------
say "Installing the kiosk launcher"
install -D -m 755 "$HERE/open-kiosk.sh" "$PREFIX/kiosk/open-kiosk.sh"
DESKTOP_ENTRY="[Desktop Entry]
Type=Application
Name=DJP VMS Kiosk
Comment=Open the visitor kiosk full screen
Exec=$PREFIX/kiosk/open-kiosk.sh
Icon=web-browser
Terminal=false
X-GNOME-Autostart-Delay=5"
DESKTOP_DIR=$(as_user xdg-user-dir DESKTOP 2>/dev/null || echo "$KIOSK_HOME/Desktop")
as_user mkdir -p "$DESKTOP_DIR" "$KIOSK_HOME/.config/autostart"
for f in "$DESKTOP_DIR/djp-vms-kiosk.desktop" "$KIOSK_HOME/.config/autostart/djp-vms-kiosk.desktop"; do
  printf '%s\n' "$DESKTOP_ENTRY" | as_user tee "$f" >/dev/null
  chmod 755 "$f"
done
# GNOME only launches desktop icons marked trusted; needs the user's session, so it may not work over SSH.
as_user dbus-launch gio set "$DESKTOP_DIR/djp-vms-kiosk.desktop" metadata::trusted true >/dev/null 2>&1 || true

# --- Check ------------------------------------------------------------------------------------------------
sleep 2
STATUS=$(curl -s --max-time 3 http://127.0.0.1:8765/status || true)
echo
printf '\033[1;32mKiosk installed.\033[0m\n'
echo "  Server:   $SERVER"
echo "  Agent:    ${STATUS:-not answering (journalctl -u vms-agent)}"
echo "  Browser:  $BROWSER"
echo "  Open:     double-click 'DJP VMS Kiosk' on the desktop (also opens at login)"
echo "  Exit:     Alt+F4"
echo
echo "If the scanner was plugged in before this install, unplug and replug it once."
