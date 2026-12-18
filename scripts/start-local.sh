#!/usr/bin/env bash
# Start the native Flask app with its existing local Docker MySQL container.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -x .venv/bin/python || ! -f .env ]]; then
  echo "Complete the macOS setup in docs/deployment.md first." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "Open Docker Desktop, wait for its engine to start, and retry." >&2
  exit 1
fi

docker start scamshield-mysql-local >/dev/null

echo "Waiting for MySQL..."
.venv/bin/python - <<'PY'
import time
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from app.config import settings

database = settings()["SQLALCHEMY_DATABASE_URI"]
if not database or not database.startswith("mysql+"):
    raise SystemExit("Set DATABASE_URL to the project's MySQL connection in .env.")
engine = create_engine(database, connect_args={"connect_timeout": 2})
try:
    for attempt in range(30):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            print("MySQL is ready.")
            break
        except SQLAlchemyError:
            time.sleep(1)
    else:
        raise SystemExit("MySQL connection failed. Check DATABASE_URL and the project container.")
finally:
    engine.dispose()
PY

.venv/bin/flask --app run.py db upgrade
if curl -fsS --max-time 4 http://127.0.0.1:5000/api/v1/health >/dev/null 2>&1; then
  echo "ScamShield AI is already running at http://127.0.0.1:5000"
else
  echo "Open http://127.0.0.1:5000"
  exec .venv/bin/flask --app run.py run --host 127.0.0.1 --port 5000
fi
