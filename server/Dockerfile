# Multi-stage, multi-arch (linux/amd64 + linux/arm64) Dockerfile for MusicAlive
ARG NODE_IMAGE=node:20-alpine
ARG BASE_IMAGE=python:3.11-slim

# --- Stage 1: Build Frontend SPA ---
FROM ${NODE_IMAGE} AS web-builder
ARG NPM_REGISTRY=

WORKDIR /web
COPY web/package.json web/package-lock.json* ./
RUN if [ -n "${NPM_REGISTRY}" ]; then npm config set registry "${NPM_REGISTRY}"; fi \
    && if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY web/ ./
RUN npm run build

# --- Stage 2: Python FastAPI Runtime ---
FROM ${BASE_IMAGE}
ARG APT_MIRROR=
ARG PIP_INDEX_URL=

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

RUN if [ -n "${APT_MIRROR}" ]; then \
        sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources 2>/dev/null || true; \
        sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list 2>/dev/null || true; \
    fi \
    && apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY server/requirements.txt /app/requirements.txt
RUN if [ -n "${PIP_INDEX_URL}" ]; then \
        pip install --no-cache-dir -i "${PIP_INDEX_URL}" -r /app/requirements.txt; \
    else \
        pip install --no-cache-dir -r /app/requirements.txt; \
    fi

COPY server/ /app/server/
COPY --from=web-builder /web/dist/ /app/static/

EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/api/health', timeout=3)" || exit 1
CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8090"]
