#!/usr/bin/env bash
# Entrypoint for the single-service image (deploy/Dockerfile.app).
#
# Starts the editor engine on loopback only, then the Node sign-in server on the public port.
# If EITHER process exits, the other is stopped and this script fails, so the container restarts
# instead of running half-working.
set -euo pipefail

# The engine trusts the X-Studio-User header, so it must never listen on an address the outside can reach.
export EDITOR_HOST=127.0.0.1

cd /app/editor
python api_server.py &
ENGINE_PID=$!

cd /app/dash
node server/index.cjs &
DASH_PID=$!

# Stop both when the first one exits, and pass on a failure exit code.
wait -n "$ENGINE_PID" "$DASH_PID" || true
echo "[start-app] a process exited; stopping the other" >&2
kill "$ENGINE_PID" "$DASH_PID" 2>/dev/null || true
wait 2>/dev/null || true
exit 1
