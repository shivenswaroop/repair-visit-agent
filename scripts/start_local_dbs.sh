#!/usr/bin/env bash
# Start user-space PostgreSQL and MongoDB when Docker is unavailable.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUNTIME="$ROOT/.runtime"
export PATH="$RUNTIME/pgsql/bin:$PATH"
export LD_LIBRARY_PATH="$RUNTIME/pgsql/lib:${LD_LIBRARY_PATH:-}"

if [[ ! -x "$RUNTIME/pgsql/bin/postgres" || ! -x "$RUNTIME/mongodb-linux-x86_64-ubuntu2204-7.0.16/bin/mongod" ]]; then
  echo "Local DB binaries are missing. Prefer: docker compose up -d"
  exit 1
fi

mkdir -p "$RUNTIME/mongodata"
if [[ ! -f "$RUNTIME/pgdata/PG_VERSION" ]]; then
  initdb -D "$RUNTIME/pgdata" --username=repair --auth=trust --no-locale --encoding=UTF8
fi
pg_ctl -D "$RUNTIME/pgdata" -o "-p 5433 -k /tmp" -l "$RUNTIME/postgres.log" start || true
"$RUNTIME/mongodb-linux-x86_64-ubuntu2204-7.0.16/bin/mongod" \
  --dbpath "$RUNTIME/mongodata" --port 27018 --bind_ip 127.0.0.1 \
  --logpath "$RUNTIME/mongo.log" --fork || true

"$ROOT/.venv/bin/python" - <<'PY'
from pathlib import Path
import psycopg
conn = psycopg.connect(host="127.0.0.1", port=5433, user="repair", dbname="postgres", autocommit=True)
cur = conn.cursor()
cur.execute("SELECT 1 FROM pg_database WHERE datname='repair_visits'")
if not cur.fetchone():
    cur.execute("CREATE DATABASE repair_visits")
conn.close()
conn = psycopg.connect(host="127.0.0.1", port=5433, user="repair", dbname="repair_visits", autocommit=True)
conn.execute(Path("db/postgres_schema.sql").read_text())
conn.close()
print("PostgreSQL :5433 and MongoDB :27018 are ready.")
PY
