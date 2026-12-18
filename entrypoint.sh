#!/bin/sh
set -e

# データディレクトリの作成
mkdir -p /app/data

# ポート番号の取得 (Cloud Run は PORT=8080 を自動指定)
PORT=${PORT:-8000}

# GCS から既存のデータベースをリカバリ（失敗時は split-brain 防止のため即停止）
if [ -n "$GCS_LITESTREAM_BACKUP_BUCKET" ]; then
  echo "Attempting database restore from GCS..."
  if ! litestream restore -config /etc/litestream.yml -if-replica-exists /app/data/app.db; then
    echo "FATAL: Litestream restore from GCS failed. Aborting startup to prevent split-brain." >&2
    exit 1
  fi
fi

# Alembic マイグレーション実行保証（スキーマ最新化 / フェイルセーフ）
echo "Checking database migration baseline..."
DB_PATH="/app/data/app.db"
if [ -f "$DB_PATH" ]; then
  HAS_BIKES=$(sqlite3 "$DB_PATH" "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='bikes';" || echo 0)
  HAS_ALEMBIC=$(sqlite3 "$DB_PATH" "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='alembic_version';" || echo 0)
  if [ "$HAS_BIKES" = "1" ] && [ "$HAS_ALEMBIC" = "0" ]; then
    echo "Existing database detected without alembic_version. Stamping baseline 0001..."
    alembic stamp 0001
  fi
fi

echo "Running Alembic migrations..."
alembic upgrade head
export SKIP_LIFESPAN_MIGRATION=true

# Litestream の監視下で FastAPI (uvicorn app.main:app) を実行
if [ -n "$GCS_LITESTREAM_BACKUP_BUCKET" ]; then
  echo "Starting Litestream replication with uvicorn on port ${PORT}..."
  exec litestream replicate -config /etc/litestream.yml -exec "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"
else
  echo "Starting uvicorn on port ${PORT}..."
  exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
fi
