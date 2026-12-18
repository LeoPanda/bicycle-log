#!/usr/bin/env bash
set -euo pipefail

# One-shot initialization script for empty SQLite DB and initial Litestream GCS replica push.
# Usage:
#   GCS_LITESTREAM_BACKUP_BUCKET=<bucket-name> ./scripts/init_gcs_replica.sh
#   ./scripts/init_gcs_replica.sh <bucket-name>

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

BUCKET_NAME="${1:-${GCS_LITESTREAM_BACKUP_BUCKET:-}}"
if [ -z "${BUCKET_NAME}" ]; then
  echo "ERROR: GCS_LITESTREAM_BACKUP_BUCKET is required (pass as arg or env var)." >&2
  exit 1
fi

for cmd in litestream sqlite3; do
  if ! command -v "${cmd}" >/dev/null; then
    echo "ERROR: Required command '${cmd}' was not found in PATH." >&2
    exit 1
  fi
done

ALEMBIC_BIN=""
if command -v alembic >/dev/null; then
  ALEMBIC_BIN="alembic"
elif [ -x "${ROOT_DIR}/.venv/bin/alembic" ]; then
  ALEMBIC_BIN="${ROOT_DIR}/.venv/bin/alembic"
else
  echo "ERROR: 'alembic' command was not found in PATH or .venv/bin/alembic." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

INIT_DB_PATH="${TMP_DIR}/app.db"
LITESTREAM_CFG="${TMP_DIR}/litestream.yml"

cat > "${LITESTREAM_CFG}" <<EOF
dbs:
  - path: ${INIT_DB_PATH}
    replicas:
      - type: gcs
        bucket: "${BUCKET_NAME}"
        path: db
EOF

echo "Checking for existing Litestream replica in gs://${BUCKET_NAME}/db ..."
EXISTING_CHECK_DB="${TMP_DIR}/existing_check.db"
litestream restore -if-replica-exists -config "${LITESTREAM_CFG}" -o "${EXISTING_CHECK_DB}" "${INIT_DB_PATH}"
if [ -f "${EXISTING_CHECK_DB}" ]; then
  echo "Existing replica detected in gs://${BUCKET_NAME}/db. Aborting to prevent overwriting production data." >&2
  exit 1
fi

echo "Creating empty SQLite database with Alembic migrations at ${INIT_DB_PATH} ..."
(
  cd "${ROOT_DIR}/backend"
  DATABASE_URL="sqlite:///${INIT_DB_PATH}" "${ALEMBIC_BIN}" upgrade head
)

sqlite3 "${INIT_DB_PATH}" "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;"

echo "Pushing initial Litestream snapshot/WAL generation to gs://${BUCKET_NAME}/db ..."
litestream replicate -config "${LITESTREAM_CFG}" -exec "sqlite3 ${INIT_DB_PATH} 'PRAGMA wal_checkpoint(FULL);'"

echo "Initial GCS Litestream replica created successfully at gs://${BUCKET_NAME}/db."
