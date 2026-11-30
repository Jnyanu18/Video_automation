#!/usr/bin/env bash
# Entrypoint for the single-service production image (Dockerfile / deploy/Dockerfile.app).
#
# Starts the editor engine on loopback only, then the Node sign-in server on the public port.
# Works on both Oracle Docker Compose (with /data volume) and Railway (dynamic $PORT + DATABASE_URL).
set -euo pipefail

# If started as root (e.g. Railway volume with RAILWAY_RUN_UID=0), fix /data ownership then drop to app user.
if [ "$(id -u)" -eq 0 ] && command -v setpriv >/dev/null 2>&1 && id app >/dev/null 2>&1; then
  mkdir -p "${DATA_DIR:-/data}/storage" "${DATA_DIR:-/data}/users" "${DATA_DIR:-/data}/agent_queue" "${DATA_DIR:-/data}/soundtrack" 2>/dev/null || true
  chown -R app:app "${DATA_DIR:-/data}" /tmp/studio-data 2>/dev/null || true
  exec setpriv --reuid=app --regid=app --init-groups /app/start-app.sh
fi

# Determine writable data root (use /data if writable, else fall back to /tmp/studio-data).
DATA_ROOT="${DATA_DIR:-/data}"
if ! (mkdir -p "$DATA_ROOT/storage" "$DATA_ROOT/users" "$DATA_ROOT/agent_queue" "$DATA_ROOT/soundtrack" 2>/dev/null \
      && touch "$DATA_ROOT/.writable_check" 2>/dev/null && rm -f "$DATA_ROOT/.writable_check"); then
  echo "[start-app] WARNING: $DATA_ROOT is not writable; falling back to /tmp/studio-data (mount a volume at /data for persistence)" >&2
  DATA_ROOT="/tmp/studio-data"
  mkdir -p "$DATA_ROOT/storage" "$DATA_ROOT/users" "$DATA_ROOT/agent_queue" "$DATA_ROOT/soundtrack"
fi

export UPLOAD_DIR="${UPLOAD_DIR:-$DATA_ROOT/storage}"
export EDITOR_UPLOADS_DIR="${EDITOR_UPLOADS_DIR:-$UPLOAD_DIR}"
export EDITOR_USERS_DIR="${EDITOR_USERS_DIR:-$DATA_ROOT/users}"
export AGENT_QUEUE_DIR="${AGENT_QUEUE_DIR:-$DATA_ROOT/agent_queue}"
export EDITOR_SOUNDTRACK_DIR="${EDITOR_SOUNDTRACK_DIR:-$DATA_ROOT/soundtrack}"
export USERS_FILE="${USERS_FILE:-$UPLOAD_DIR/users.json}"

# Auto-map Railway standard variables if studio-specific names were not explicitly set.
if [ -z "${STUDIO_DATABASE_URL:-}" ] && [ -n "${DATABASE_URL:-}" ]; then
  export STUDIO_DATABASE_URL="$DATABASE_URL"
fi
if [ -z "${PUBLIC_BASE_URL:-}" ] && [ -n "${RAILWAY_PUBLIC_DOMAIN:-}" ]; then
  export PUBLIC_BASE_URL="https://${RAILWAY_PUBLIC_DOMAIN}"
fi
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
export TRUST_PROXY="${TRUST_PROXY:-true}"
export MAX_UPLOAD_MB="${MAX_UPLOAD_MB:-1200}"

# Seed soundtrack catalog.json on first boot if the volume is empty.
if [ ! -f "$EDITOR_SOUNDTRACK_DIR/catalog.json" ] && [ -f /app/editor/soundtrack/library/catalog.json ]; then
  cp /app/editor/soundtrack/library/catalog.json "$EDITOR_SOUNDTRACK_DIR/catalog.json"
fi

# Optional first-boot admin bootstrap (for Railway where no interactive shell runs before boot).
if [ ! -f "$USERS_FILE" ] && [ -n "${BOOTSTRAP_ADMIN_EMAIL:-}" ] && [ -n "${BOOTSTRAP_ADMIN_PASSWORD:-}" ]; then
  echo "[start-app] Creating bootstrap admin account for $BOOTSTRAP_ADMIN_EMAIL"
  (cd /app/dash && node server/create-user.cjs "$BOOTSTRAP_ADMIN_EMAIL" "$BOOTSTRAP_ADMIN_PASSWORD") || true
fi

# Optional background soundtrack download when SOUNDTRACK_AUTO_SETUP=1 and no tracks exist yet.
if [ "${SOUNDTRACK_AUTO_SETUP:-0}" = "1" ] && [ "$(ls -1 "$EDITOR_SOUNDTRACK_DIR/tracks/"*.mp3 2>/dev/null | wc -l)" -eq 0 ]; then
  echo "[start-app] Starting background soundtrack setup into $EDITOR_SOUNDTRACK_DIR..."
  (cd /app/editor && python -m soundtrack setup > "$DATA_ROOT/soundtrack-setup.log" 2>&1 || true) &
fi

# The engine trusts X-Studio-User, so it MUST bind to 127.0.0.1 only.
export HOST="${HOST:-0.0.0.0}"
export PORT="${PORT:-8787}"
export EDITOR_HOST=127.0.0.1
export EDITOR_PORT=8793
export EDITOR_URL="http://127.0.0.1:8793"

cd /app/editor
python api_server.py &
ENGINE_PID=$!

cd /app/dash
node server/index.cjs &
DASH_PID=$!

# Stop both when the first one exits, and fail so the orchestrator restarts cleanly.
wait -n "$ENGINE_PID" "$DASH_PID" || true
echo "[start-app] a process exited; stopping the other" >&2
kill "$ENGINE_PID" "$DASH_PID" 2>/dev/null || true
wait 2>/dev/null || true
exit 1
