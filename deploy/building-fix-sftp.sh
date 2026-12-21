#!/bin/bash
# Lets our read-only photo user (vms_ro) use SFTP on the BUILDING server, and nothing else there. Run as root, with
# the building IT's permission, and keep a second SSH session open until it says OK.
#
#   sudo bash building-fix-sftp.sh          # check, change sshd_config, check again; restores it on any problem
#   sudo bash building-fix-sftp.sh --undo   # puts the original sshd_config back
#
# It adds one "Match User vms_ro" block to sshd_config and restarts SSH. Open sessions stay connected.
set -u
U=vms_ro
CFG=/etc/ssh/sshd_config
BAK=$CFG.bak-vms
A=/mnt/8227c8f0-0d7f-47de-a0b7-1f2586d2ef02/vms_kpdjp   # their app folder (survey 2026-12-11)

ok() { echo "OK    $*"; }
die() { echo "FAIL  $*" >&2; exit 1; }
restart() { systemctl restart ssh 2>/dev/null || systemctl restart sshd; }

[ "$(id -u)" = 0 ] || die "run with sudo"
if [ "${1:-}" = --undo ]; then
  [ -f "$BAK" ] || die "no $BAK: nothing to undo"
  cp -p "$BAK" "$CFG" && sshd -t && restart || die "could not restore $CFG from $BAK"
  ok "original $CFG restored"; exit 0
fi

id "$U" >/dev/null 2>&1 || die "user $U does not exist (deploy/BUILDING-SERVER-RECON.md)"
sshd -t || die "their sshd_config already has an error: not touching it"

effective() { sshd -T -C user=$U,host=localhost,addr=127.0.0.1 2>/dev/null | grep -qi '^forcecommand internal-sftp -R'; }
if effective; then
  ok "SFTP for $U is already set up"
else
  grep -qiE "^[[:space:]]*Match[[:space:]]+User[[:space:]]+$U\b" "$CFG" && die "$CFG already has another block for $U: look at it by hand"
  [ -f "$BAK" ] || cp -p "$CFG" "$BAK"
  NOW=$(mktemp); cp -p "$CFG" "$NOW"
  printf '\nMatch User %s\n    ForceCommand internal-sftp -R\n    AllowTcpForwarding no\n    X11Forwarding no\n    PermitTTY no\n' $U >> "$CFG"
  if sshd -t && effective && restart && sleep 1 && { systemctl is-active -q ssh || systemctl is-active -q sshd; }; then
    ok "SSH restarted; $U can only read files over SFTP (original kept in $BAK)"
  else
    cp -p "$NOW" "$CFG"; restart
    die "did not work: original settings restored"
  fi
  rm -f "$NOW"
fi

# The folders our server reads, as that user.
for d in webcam card; do
  f=$(find "$A/dir_uploads/visitor/area_3/$d" -maxdepth 1 -type f 2>/dev/null | head -1)
  if [ -z "$f" ]; then echo "      no file found in area_3/$d"
  elif runuser -u $U -- test -r "$f" 2>/dev/null; then ok "$U can read area_3/$d"
  else echo "FAIL  $U cannot read area_3/$d: setfacl -R -m u:$U:rX $A/dir_uploads"; fi
done
echo "      SSH ports: $(sshd -T 2>/dev/null | awk '$1=="port"{printf "%s ", $2}')"
echo
echo "Last check, with the $U password:  sftp -P 8022 $U@127.0.0.1   ->  'sftp>' must appear; type: bye"
