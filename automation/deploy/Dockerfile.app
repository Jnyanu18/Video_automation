# syntax=docker/dockerfile:1.7
#
# ONE service: the sign-in server + web app (Node, public) and the editor engine (Python, loopback only).
# Build context is automation/ :   docker build -f deploy/Dockerfile.app .
#
# Why one container: the engine has no auth of its own and trusts the X-Studio-User header. Inside this
# container it listens on 127.0.0.1 only, so the only thing that can reach it is the Node server beside it,
# which sets that header from the signed session. Nothing in this image is reachable from outside except
# the Node server's port, which Caddy proxies to.

# ---- stage 1: the Expo web export (the frontend) --------------------------------
FROM node:22-bookworm-slim AS webbuild
WORKDIR /build
COPY app/package.json app/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app ./
RUN npx expo export --platform web --output-dir /build/dist \
 && test -f /build/dist/index.html

# ---- stage 2: the single runtime ------------------------------------------------
FROM node:22-bookworm AS node_src

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg: the engine's 126 call sites. fonts: burned-in captions. bash: the entrypoint waits on both processes.
# The lib* list is what chrome-headless-shell needs to start at all.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg ca-certificates curl bash unzip \
      fonts-dejavu-core fonts-liberation \
      libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
      libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 \
      libpango-1.0-0 libcairo2 \
 && rm -rf /var/lib/apt/lists/*

# Node from the official image (the sign-in server and the givemotion renderer both need it).
COPY --from=node_src /usr/local/bin/node /usr/local/bin/node
COPY --from=node_src /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && node --version && npm --version

# chrome-headless-shell for the captions renderer and givemotion (CHROME_PATH). arm64 builds exist for it.
RUN npx --yes @puppeteer/browsers install chrome-headless-shell@stable --path /opt/chrome \
 && ln -s "$(find /opt/chrome -type f -name chrome-headless-shell | head -n1)" /usr/bin/chrome-headless-shell \
 && chrome-headless-shell --version
ENV CHROME_PATH=/usr/bin/chrome-headless-shell

# Python deps from the lockfile, never the floating >= requirements.txt.
COPY editor/requirements.lock.txt /tmp/requirements.lock.txt
RUN pip install -r /tmp/requirements.lock.txt

# Whisper weights baked in, so no client's first job waits on a download.
ENV HF_HOME=/opt/models
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('base', compute_type='int8')" \
 && du -sh /opt/models

# givemotion: the renderer the creative director writes for. Pinned to the version the vendored skill pack documents.
RUN npm install -g givemotion@0.1.6 && givemotion --version

# ---- the engine (Python) --------------------------------------------------------
COPY editor /app/editor
RUN test -f /app/editor/skills/givemotion/SKILL.md \
 || (echo 'BUILD FAILED: editor/skills/givemotion/SKILL.md is missing (python -m studio.director_skills sync)' >&2 && exit 1)
# The 41 CC0 one-shots: a missing sfx dir kills auto-edit, recipes and posts. Fail the build rather than ship without them.
RUN test "$(ls -1 /app/editor/assets/sfx/*.wav 2>/dev/null | wc -l)" -ge 40 \
 || (echo 'BUILD FAILED: editor/assets/sfx is missing the CC0 wavs' >&2 && exit 1)

# studio/workflows.py reads the workflow JSON from <automation>/n8n, which is /app/n8n here.
COPY n8n/*.json /app/n8n/

# ---- the sign-in server and web app (Node) --------------------------------------
# server/config.cjs does require('../lib/core.js'), so lib/ must sit beside server/.
COPY package.json /app/dash/package.json
COPY server /app/dash/server
COPY lib /app/dash/lib
COPY adapters /app/dash/adapters
COPY --from=webbuild /build/dist /app/dash/web/dist

# Run unprivileged. /data is the only writable path (compose mounts a volume there).
RUN useradd --create-home --uid 10001 app \
 && mkdir -p /data/storage /data/users /data/agent_queue /data/soundtrack /tmp/studio-data \
 && chown -R app:app /data /app /tmp/studio-data
USER app

COPY --chmod=0755 deploy/start-app.sh /app/start-app.sh

ENV HOST=0.0.0.0 \
    PORT=8787 \
    NODE_ENV=production \
    WEB_DIR=/app/dash/web/dist \
    UPLOAD_DIR=/data/storage \
    EDITOR_URL=http://127.0.0.1:8793 \
    EDITOR_PORT=8793 \
    EDITOR_SFX_DIR=/app/editor/assets/sfx \
    EDITOR_USERS_DIR=/data/users \
    EDITOR_UPLOADS_DIR=/data/storage \
    AGENT_QUEUE_DIR=/data/agent_queue \
    DIRECTOR_WORKER=auto

EXPOSE 8787
# The public health check goes through the Node server (which in turn checks the engine).
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${PORT:-8787}/api/session" >/dev/null || exit 1

CMD ["/app/start-app.sh"]
