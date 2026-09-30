#!/usr/bin/env bash
# Nightly: dump the prod database into the backup bucket, which deletes dumps
# older than 14 days by itself (docs/deploy-prod.md). Run from cron on the VM;
# every run logs one line to syslog, found with `journalctl -t hr-mitra-backup`.
#
# The pipe fails as a whole (pipefail), so a dump that breaks halfway is an
# error in the log, not a truncated file that looks like a backup.
set -euo pipefail

cd "$(dirname "$0")/../.."

bucket="$(grep '^BACKUP_BUCKET=' .env.prod | cut -d= -f2)"
name="hr_mitra-$(date -u +%Y-%m-%dT%H%MZ).dump"

if docker compose -f compose.prod.yaml --env-file .env.prod exec -T db \
    sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
    | gcloud storage cp - "gs://$bucket/$name" --quiet; then
    logger -t hr-mitra-backup "backed up to gs://$bucket/$name"
else
    logger -t hr-mitra-backup -p user.err "backup FAILED ($name)"
    exit 1
fi
