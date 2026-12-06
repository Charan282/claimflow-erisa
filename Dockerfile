# Stage 1: Compile the React frontend.
FROM node:22-bookworm-slim AS frontend-build

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./

RUN npm ci --no-audit --no-fund

COPY frontend/ ./

ARG VITE_CLAIMFLOW_DEMO_MODE=true
ENV VITE_CLAIMFLOW_DEMO_MODE=${VITE_CLAIMFLOW_DEMO_MODE}

RUN npm run build


# Stage 2: Production Python runtime.
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    CLAIMFLOW_DEMO_MODE=true \
    CLAIMFLOW_SERVE_FRONTEND=true \
    DATABASE_URL=sqlite:////app/runtime/claimflow.db

WORKDIR /app/backend

COPY backend/requirements.txt ./

RUN python -m pip install --no-cache-dir -r requirements.txt

RUN groupadd --system claimflow \
    && useradd --system --gid claimflow \
       --home-dir /app claimflow \
    && mkdir -p /app/runtime /app/frontend/dist \
    && chown claimflow:claimflow /app/runtime \
    && chmod 700 /app/runtime

COPY backend/app/ ./app/
COPY backend/alembic/ ./alembic/
COPY backend/alembic.ini ./

COPY data/ /app/data/

COPY --from=frontend-build \
    /build/frontend/dist/ /app/frontend/dist/

COPY scripts/start_cloud.sh /app/start_cloud.sh

RUN chmod 755 /app/start_cloud.sh

USER claimflow

EXPOSE 8000

CMD ["/app/start_cloud.sh"]
