# Docker multi-stage (fase 6 PR 1): imagen de API reproducible.
# El front lo construye su propio stage y la API sirve los estáticos,
# con lo que un solo contenedor despliegable basta para un VPS pequeño.

# --- Stage 1: front (web SPA + widget IIFE) ---
FROM node:22-alpine AS front
WORKDIR /build
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml web/
RUN --mount=type=cache,target=/root/.local/share/pnpm/store \
    pnpm -C web install --frozen-lockfile --ignore-scripts
COPY web/ web/
COPY packages/ packages/
RUN pnpm -C web build

COPY widget/package.json widget/pnpm-lock.yaml widget/
WORKDIR /build/widget
RUN --mount=type=cache,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts
COPY widget/ ./
RUN pnpm build
WORKDIR /build

# --- Stage 2: backend (uv, dependencias congeladas) ---
FROM python:3.12-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev
COPY backend/app/ app/
# Migraciones viajan con la imagen: el despliegue ejecuta alembic upgrade head.
COPY alembic.ini .
COPY migrations/ ./migrations/

# --- Stage 3: runtime mínimo ---
FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN useradd --create-home pase
WORKDIR /app
RUN mkdir /app/data \
    && chown pase:pase /app/data
WORKDIR /app
COPY --from=backend /app/app /app/app
COPY --from=backend /app/alembic.ini /app/alembic.ini
COPY --from=backend /app/migrations /app/migrations
COPY --from=backend /app/.venv /app/.venv
# Los estáticos del front y del widget viajan en la imagen:
COPY --from=front /build/web/dist /app/static/web
COPY --from=front /build/widget/dist /app/static/widget
ENV PATH="/app/.venv/bin:${PATH}"
USER pase
EXPOSE 8000
# create_app() sirve static/ si STATIC_DIR apunta aquí (ver bootstrap).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "/app"]
