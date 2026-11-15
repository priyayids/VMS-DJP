#!/bin/sh
# Wipes the DEMO database and fills it with fresh invented data whose "today" is now. Run on the demo host only:
#   sh deploy/demo/reseed.sh            (from /srv/demo-vms; prints the staff password and kiosk token)
set -eu
cd "$(dirname "$0")/../.."
C="docker compose -p demo-vms --env-file .env -f deploy/server-windows/compose.yml -f deploy/demo/compose.yml"
[ "$($C ps -q db)" ] || { echo "demo-vms stack is not running here" >&2; exit 1; }
$C exec -T -e PGOPTIONS="-c client_min_messages=warning" db psql -U vms -d vms -v ON_ERROR_STOP=1 -q -c \
  "DO \$\$ DECLARE t text; BEGIN
     FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public'
              AND tablename NOT IN ('alembic_version', 'id_type') LOOP  -- id_type: lookup rows only migrations create
       EXECUTE format('TRUNCATE %I RESTART IDENTITY CASCADE', t);
     END LOOP; END \$\$;"
$C run --rm -T -e VMS_NEW_PASSWORD="${DEMO_PASSWORD:-}" api vms-admin seed-demo --days "${DEMO_DAYS:-180}"
