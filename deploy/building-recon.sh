#!/bin/bash
# Read-only survey of the building VMS server for the Kartu Visitor integration. Changes nothing.
# Run on their server:  sudo bash building-recon.sh      (guide: deploy/BUILDING-SERVER-RECON.md)
# Output: ./building-recon-<host>-<date>.txt. Passwords are masked; no visitor names, ID numbers or photos.
DB=${DB_NAME:-vms_kpdjpnew}
OUT="$PWD/building-recon-$(hostname)-$(date +%F-%H%M).txt"
exec > >(tee "$OUT") 2>&1
h() { printf '\n===== %s =====\n' "$*"; }
mask() { sed -E "s/((pass|pwd|secret|key)[A-Za-z0-9_]*[]'\"]*[[:space:]]*(=>|=|:|,)[[:space:]]*).*/\1***masked***/I"; }

h SYSTEM
hostname; head -2 /etc/os-release; uname -r; date
timedatectl 2>/dev/null | grep -E 'Time zone|synchronized'
ip -br addr

h LISTENING PORTS
ss -tlnp

h PROCESSES AND SERVICES
ps -eo user,pid,args | grep -Ei 'mysql|maria|nginx|apache|httpd|php|node|java|python|sshd|smbd' | grep -v grep
for s in mariadb mysql nginx apache2 httpd php-fpm sshd smbd; do
  systemctl cat "$s" 2>/dev/null | grep -E '^(# /|ExecStart=|WorkingDirectory=|User=)'
done
command -v docker >/dev/null && docker ps --format '{{.Names}}  {{.Image}}  {{.Ports}}'

h FIREWALL
ufw status 2>/dev/null; firewall-cmd --list-all 2>/dev/null; iptables -S 2>/dev/null | head -40

h WEB SERVER
nginx -v 2>&1 | grep -i version; apachectl -v 2>/dev/null | head -1
nginx -T 2>/dev/null | grep -E '^[[:space:]]*(server_name|listen|root|alias|location)[[:space:]]'
apachectl -S 2>/dev/null
grep -rhE '^[[:space:]]*(DocumentRoot|Alias|ServerName|Listen)' /etc/apache2 /etc/httpd 2>/dev/null | sort -u

h MEDIA FOLDERS
find / \( -path /proc -o -path /sys -o -path /run \) -prune -o -type d -path '*media/webcam' -print 2>/dev/null |
while read -r d; do
  echo "$d  owner=$(stat -c '%U:%G %a' "$d")  files=$(ls "$d" | wc -l)  size=$(du -sh "$d" | cut -f1)"
  ls -t "$d" | head -3
done

h APP DB CONFIG - passwords masked, read the real one on screen
find /var/www /srv /opt /home /usr/share/nginx -maxdepth 6 -type f \( -name .env -o -name 'config*.php' \
  -o -name 'database.php' -o -name 'koneksi*.php' -o -name 'conn*.php' -o -name 'db*.php' -o -name 'config*.js*' \) \
  -not -path '*/node_modules/*' -not -path '*/vendor/*' 2>/dev/null |
while read -r f; do
  echo "--- $f"; grep -iE 'host|user|pass|pwd|db|database|port|media|upload' "$f" | mask | head -25
done

h MARIADB SERVER CONFIG
mariadb --version 2>/dev/null || mysql --version
grep -rhE '^[[:space:]]*(port|bind-address|socket|skip-networking|datadir)' /etc/mysql /etc/my.cnf /etc/my.cnf.d 2>/dev/null

h SSH AND SFTP
sshd -T 2>/dev/null | grep -E '^(port|listenaddress|passwordauthentication|pubkeyauthentication|subsystem)'
for k in /etc/ssh/ssh_host_*_key.pub; do ssh-keygen -lf "$k"; done

h DATABASE "$DB" - read only
read -rp 'DB user (Enter = skip the database part): ' DBU
if [ -n "$DBU" ]; then
  read -rsp 'DB password (not shown, not saved): ' MYSQL_PWD; echo; export MYSQL_PWD
  q() { mysql -h "${DB_HOST:-localhost}" -P "${DB_PORT:-3306}" -u "$DBU" --force "$@" "$DB"; }
  q -t <<'SQL'
SELECT VERSION(), NOW(), @@system_time_zone, @@time_zone, @@port, @@bind_address, @@character_set_database;
SHOW GRANTS FOR CURRENT_USER();
SELECT user, host, plugin FROM mysql.user ORDER BY user;
SHOW DATABASES;
SELECT TABLE_NAME, TABLE_ROWS FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() ORDER BY 1;
SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT
FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, ORDINAL_POSITION;
-- section names: which area/instansi is DJP
SELECT branch_ID, branch_code, branch_title, branch_flag FROM sets_branch ORDER BY 1;
SELECT instansID, instans_areaID, instans_floorID, instans_title, instans_flag FROM sets_instansi ORDER BY 2, 1;
-- visits per area/instansi: today, then the last 30 days
SELECT visitor_areaID, visitor_instancID, COUNT(*) today FROM sets_transvisitor
WHERE visitor_date = CURDATE() GROUP BY 1, 2 ORDER BY 3 DESC;
SELECT visitor_areaID, visitor_instancID, COUNT(*) last_30_days, MAX(visitor_date) latest FROM sets_transvisitor
WHERE visitor_date >= CURDATE() - INTERVAL 30 DAY GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 20;
-- badge format and reuse
SELECT visitor_numbadge, COUNT(*) uses_7_days FROM sets_transvisitor
WHERE visitor_date >= CURDATE() - INTERVAL 7 DAY GROUP BY 1 ORDER BY 1 LIMIT 60;
-- what visitor_checkOut holds before checkout, and what visitor_flag means
SELECT CASE WHEN visitor_checkOut IS NULL THEN 'NULL'
            WHEN CAST(visitor_checkOut AS CHAR) LIKE '0000%' THEN 'zero date'
            WHEN visitor_checkOut = visitor_checkIn THEN 'same as checkIn'
            ELSE 'a time' END checkout_state,
       visitor_flag, COUNT(*) n, MIN(CAST(visitor_checkOut AS CHAR)) example
FROM sets_transvisitor WHERE visitor_date >= CURDATE() - INTERVAL 7 DAY GROUP BY 1, 2 ORDER BY 3 DESC;
-- ID number shapes (lengths only, no numbers)
SELECT LENGTH(visitor_identitynumber) len, visitor_identitynumber REGEXP '^[0-9]+$' digits_only, COUNT(*) n
FROM sets_transvisitor WHERE visitor_date >= CURDATE() - INTERVAL 30 DAY GROUP BY 1, 2 ORDER BY 3 DESC;
-- image values: paths or base64?
SELECT visitorID, visitor_date, LEFT(visitor_imgreal, 100) imgreal, LEFT(visitor_imgktp, 100) imgktp,
       LENGTH(visitor_imgreal) len FROM sets_transvisitor WHERE visitor_imgreal <> '' ORDER BY visitorID DESC LIMIT 5;
SQL
  IMG=$(q -N -e "SELECT visitor_imgreal FROM sets_transvisitor WHERE visitor_imgreal <> '' ORDER BY visitorID DESC LIMIT 1")
  unset MYSQL_PWD

  h IMAGE TEST - one face image, nothing copied
  if [ -n "$IMG" ] && [ ${#IMG} -lt 300 ]; then
    echo "value: $IMG"
    echo "file on disk:"
    find / \( -path /proc -o -path /sys -o -path /run \) -prune -o -type f -name "$(basename "$IMG")" -print 2>/dev/null | head -3
    for base in http://127.0.0.1 "http://$(hostname -I | awk '{print $1}')" "https://$(hostname -I | awk '{print $1}')"; do
      curl -sk -m 5 -o /dev/null -w "$base/${IMG#/} -> HTTP %{http_code} %{content_type} %{size_download} bytes\n" "$base/${IMG#/}"
    done
  else
    echo "no short image value (empty or ${#IMG} characters: probably base64 in the column)"
  fi
fi

echo; echo "Saved: $OUT"
