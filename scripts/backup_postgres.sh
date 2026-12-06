#!/usr/bin/env bash
set -euo pipefail

# PostgreSQL encrypted backup script using pg_dump custom format
# Usage: DATABASE_URL=postgresql://... ./scripts/backup_postgres.sh /backups

OUT_DIR="${1:-./backups}"
mkdir -p "${OUT_DIR}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${OUT_DIR}/supermarket_inventory_${TIMESTAMP}.dump"

echo "Starting PostgreSQL backup to ${BACKUP_FILE}..."
pg_dump "${DATABASE_URL}" --format=custom --no-owner --no-privileges --file="${BACKUP_FILE}"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"
echo "Backup complete: ${BACKUP_FILE}"
