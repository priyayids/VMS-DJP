#!/usr/bin/env bash
# Opens the DJP VMS kiosk full screen. Safe to double-click any time: a running kiosk window is replaced.
set -u
CONF=/etc/vms-kiosk.conf
PROFILE="$HOME/.config/djp-vms-kiosk"

msg() {
  echo "$*"
  command -v notify-send >/dev/null && notify-send -a "DJP VMS Kiosk" "DJP VMS Kiosk" "$*" 2>/dev/null
}

# shellcheck disable=SC1090
. "$CONF" 2>/dev/null || { msg "Not set up: run deploy/kiosk-linux/install.sh"; exit 1; }

# At boot the network can come up after the desktop: wait up to 2 minutes for the server.
for i in $(seq 1 60); do
  curl -sf --max-time 3 "$VMS_SERVER/api/version" >/dev/null && break
  [ "$i" = 1 ] && msg "Waiting for the server $VMS_SERVER ..."
  sleep 2
done

curl -sf --max-time 2 http://127.0.0.1:8765/status >/dev/null \
  || msg "Scanner agent is not running. Ask IT: sudo systemctl restart vms-agent"

pkill -f -- "--user-data-dir=$PROFILE" && sleep 1
# After a crash or power cut Chrome offers to restore pages; mark the last exit as clean so it does not.
sed -i 's/"exit_type":"Crashed"/"exit_type":"Normal"/; s/"exited_cleanly":false/"exited_cleanly":true/' \
  "$PROFILE/Default/Preferences" 2>/dev/null

# The token is passed every time: the page stores it and removes it from the address bar, so a wiped browser
# profile re-enrols by itself.
exec "$VMS_BROWSER" --kiosk --user-data-dir="$PROFILE" \
  --no-first-run --no-default-browser-check --noerrdialogs --disable-infobars \
  --disable-session-crashed-bubble --disable-features=Translate --password-store=basic \
  --overscroll-history-navigation=0 --disable-pinch \
  "$VMS_SERVER/?kiosk_token=$VMS_KIOSK_TOKEN" >/dev/null 2>&1
