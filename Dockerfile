# syntax=docker/dockerfile:1.7
#
# Full Single-Container Production Image (Railway + Docker)
# Includes: Expo web build + Node sign-in gateway + Python FastAPI engine +
#           FFmpeg + faster-whisper + chrome-headless-shell + givemotion + Remotion motion-kit + Postgres driver.

# ---- stage 1: the Expo web export (the frontend) --------------------------------
FROM node:22-bookworm-slim AS webbuild
WORKDIR /build
COPY automation/app/package.json automation/app/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY automation/app ./
RUN npx expo export --platform web --output-dir /build/dist \
 && test -f /build/dist/index.html

# ---- stage 2: Node 22 binary source ----------------------------------------------
FROM node:22-bookworm AS node_src

# ---- stage 3: unified runtime ----------------------------------------------------
FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg: 126 call sites. fonts: burned-in captions. bash: wait -n entrypoint.
# lib* packages are required for chrome-headless-shell (Remotion + givemotion).
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg ca-certificates curl bash unzip \
      fonts-dejavu-core fonts-liberation \
      libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
      libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 \
      libpango-1.0-0 libcairo2 \
 && rm -rf /var/lib/apt/lists/*

# Node 22 (for dashboard server, givemotion, and Remotion motion-kit)
COPY --from=node_src /usr/local/bin/node /usr/local/bin/node
COPY --from=node_src /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && node --version && npm --version

# chrome-headless-shell for Remotion captions/cards and givemotion (CHROME_PATH)
RUN npx --yes @puppeteer/browsers install chrome-headless-shell@stable --path /opt/chrome \
 && ln -s "$(find /opt/chrome -type f -name chrome-headless-shell | head -n1)" /usr/bin/chrome-headless-shell \
 && chrome-headless-shell --version
ENV CHROME_PATH=/usr/bin/chrome-headless-shell

# givemotion: creative director renderer (HTML in, MP4 out)
RUN npm install -g givemotion@0.1.6 && givemotion --version

# Remotion motion-kit (captions + reel-frame cards; sits at /app/packages/motion-kit where combine.py looks)
WORKDIR /app/packages/motion-kit
COPY packages/motion-kit/package.json packages/motion-kit/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY packages/motion-kit ./

# Python dependencies (pinned lockfile including psycopg, faster-whisper, librosa, anthropic)
WORKDIR /app
COPY automation/editor/requirements.lock.txt /tmp/requirements.lock.txt
RUN pip install -r /tmp/requirements.lock.txt

# Bake faster-whisper base weights so first client job never stalls downloading
ENV HF_HOME=/opt/models
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('base', compute_type='int8')" \
 && du -sh /opt/models

# ---- Python engine ---------------------------------------------------------------
COPY automation/editor /app/editor
RUN test -f /app/editor/skills/givemotion/SKILL.md \
 || (echo 'BUILD FAILED: editor/skills/givemotion/SKILL.md is missing' >&2 && exit 1)
RUN test "$(ls -1 /app/editor/assets/sfx/*.wav 2>/dev/null | wc -l)" -ge 40 \
 || (echo 'BUILD FAILED: editor/assets/sfx is missing the CC0 wavs' >&2 && exit 1)

COPY automation/n8n/*.json /app/n8n/

# ---- Node sign-in gateway + Expo web app -----------------------------------------
COPY automation/package.json /app/dash/package.json
COPY automation/server /app/dash/server
COPY automation/lib /app/dash/lib
COPY automation/adapters /app/dash/adapters
COPY --from=webbuild /build/dist /app/dash/web/dist

# Non-root user; /data is where Railway Volume or Docker Compose volume mounts.
RUN useradd --create-home --uid 10001 app \
 && mkdir -p /data/storage /data/users /data/agent_queue /data/soundtrack /tmp/studio-data \
 && chown -R app:app /data /app /tmp/studio-data
USER app

COPY --chmod=0755 automation/deploy/start-app.sh /app/start-app.sh

ENV HOST=0.0.0.0 \
    PORT=8787 \
    NODE_ENV=production \
    WEB_DIR=/app/dash/web/dist \
    EDITOR_URL=http://127.0.0.1:8793 \
    EDITOR_PORT=8793 \
    EDITOR_SFX_DIR=/app/editor/assets/sfx \
    DIRECTOR_WORKER=auto

EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${PORT:-8787}/api/session" >/dev/null || exit 1

CMD ["/app/start-app.sh"]
