#!/usr/bin/env bash
set -euo pipefail

# PostgreSQL restore & verification script
# Usage: TARGET_DATABASE_URL=postgresql://... ./scripts/restore_postgres.sh ./backups/file.dump

DUMP_FILE="${1:?Path to .dump file is required}"

if [ -f "${DUMP_FILE}.sha256" ]; then
  sha256sum -c "${DUMP_FILE}.sha256"
fi

echo "Restoring ${DUMP_FILE} into target PostgreSQL database..."
pg_restore --clean --if-exists --no-owner --no-privileges --dbname="${TARGET_DATABASE_URL}" "${DUMP_FILE}"
echo "Restore complete. Verifying core row counts..."
psql "${TARGET_DATABASE_URL}" -c "SELECT count(*) AS branches FROM branches; SELECT count(*) AS movements FROM inventory_movements;"
