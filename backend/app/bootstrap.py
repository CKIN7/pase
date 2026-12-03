"""Composition root: el único lugar que instancia dependencias."""

from __future__ import annotations

from pathlib import Path

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine

from app import __version__
from app.api.ratelimit import RateLimiter, RateLimitMiddleware
from app.api.routers import admin, chat, health, search, traces
from app.config import Settings, get_settings
from app.core.booking.extractor import DeterministicExtractor
from app.core.booking.flow import BookingFlow
from app.core.errors import AppError
from app.core.orchestrator import Orchestrator
from app.core.ports.llm import REQUIRED_FOR_ANSWER
from app.core.rag.params import DEFAULT_PARAMS
from app.core.rag.retrieval import RetrievalEngine
from app.core.routing.router import IntentRouter
from app.deps import Deps
from app.logging import configure_logging
from app.providers.database import build_booking_store, build_chunk_store
from app.providers.registry import (
    build_cached_embeddings,
    build_llm,
    build_router_llm,
    build_scheduling_for_tenant,
    build_vector_store,
)
from app.providers.relational_store import RelationalTraceSink
from app.providers.tenant_registry import SettingsTenantDirectory, parse_tenants


def build_deps(settings: Settings) -> Deps:
    llm = build_llm(
        settings,
        role="answer",
        provider_name=settings.answer_provider,
        model=settings.answer_model,
        required=REQUIRED_FOR_ANSWER,
    )

    chunk_store = build_chunk_store(settings)
    cached_embeddings = build_cached_embeddings(settings, chunk_store)
    vector_store = build_vector_store(settings)

    retrieval = (
        RetrievalEngine(
            embeddings=cached_embeddings,
            vector_store=vector_store,
            chunk_repository=chunk_store,
            params=DEFAULT_PARAMS,
        )
        if cached_embeddings is not None
        else None
    )

    store = build_booking_store(settings)
    extractor = DeterministicExtractor()

    # Multi-tenant: una factoría con caché por tenant. Cada restaurante,
    # su BookingFlow con su proveedor de agenda; el store es compartido
    # (la sesión ya va segregada por tenant_id).
    directory = SettingsTenantDirectory(parse_tenants(settings))
    booking_cache: dict[str, BookingFlow] = {}

    def booking_factory(tenant_id: str) -> BookingFlow | None:
        config = directory.get(tenant_id)
        if config is None:
            return None
        if tenant_id not in booking_cache:
            booking_cache[tenant_id] = BookingFlow(
                store=store,
                extractor=extractor,
                scheduling=build_scheduling_for_tenant(settings, config),
            )
        return booking_cache[tenant_id]

    # Panel de trazas (PR 3): mismo motor que el resto de la persistencia.
    # En PostgreSQL el esquema lo lleva Alembic (migración 0002); en SQLite
    # de dev el propio sink lo crea.
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    if settings.enable_traces:
        trace_store = RelationalTraceSink(
            engine,
            create_schema=not settings.database_url.startswith("postgresql"),
        )
        # RGPD: las conversaciones auditable no viven para siempre.
        removed = trace_store.purge_older_than(settings.trace_retention_days)
        structlog.get_logger(__name__).info(
            "traces.purged", removed=removed, retention_days=settings.trace_retention_days
        )
    else:
        trace_store = None

    return Deps(
        settings=settings,
        llm=llm,
        orchestrator=Orchestrator(
            settings=settings,
            llm=llm,
            retrieval=retrieval,
            router=IntentRouter(llm=build_router_llm(settings)),
            booking_factory=booking_factory,
            trace_sink=trace_store,
        ),
        retrieval=retrieval,
        router=IntentRouter(llm=build_router_llm(settings)),
        booking_factory=booking_factory,
        tenant_directory=directory,
        trace_store=trace_store,
        vector_store=vector_store,
        embeddings=cached_embeddings,
        chunk_store=chunk_store,
    )


def create_app(settings: Settings | None = None, deps: Deps | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_deps = deps or build_deps(resolved_settings)

    configure_logging(resolved_settings.log_level, json_logs=resolved_settings.is_prod)

    app = FastAPI(
        title="Pase",
        version=__version__,
        docs_url="/docs" if not resolved_settings.is_prod else None,
        redoc_url=None,
    )
    app.state.deps = resolved_deps

    if resolved_settings.rate_limit_per_minute > 0:
        app.add_middleware(
            RateLimitMiddleware,
            limiter=RateLimiter(resolved_settings.rate_limit_per_minute),
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Tenant"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, AppError)  # noqa: S101 - garantizado por el registro
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    app.include_router(health.router, prefix="/health", tags=["health"])
    app.include_router(chat.router, prefix="/api", tags=["chat"])
    app.include_router(search.router, prefix="/api", tags=["search"])
    app.include_router(traces.router, prefix="/api/traces", tags=["traces"])
    app.include_router(admin.router, prefix="/api/admin", tags=["admin"])

    _mount_static(app, resolved_settings)
    return app


def _mount_static(app: FastAPI, settings: Settings) -> None:
    """Sirve web/ y widget/ si STATIC_DIR está configurado (imagen Docker).

    El widget queda en /widget/pase-widget.js para las dos líneas del embed
    (docs/widget-embed.md). En local, STATIC_DIR va vacío: el front corre su
    propio Vite.
    """

    root = Path(settings.static_dir) if settings.static_dir else None
    if root is None or not root.is_dir():
        return

    web_dist = root / "web"
    widget_dist = root / "widget"
    if (web_dist / "index.html").is_file():
        app.mount(
            "/assets",
            StaticFiles(directory=web_dist / "assets"),
            name="web-assets",
        )

        @app.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(web_dist / "index.html")

    if widget_dist.is_dir():
        app.mount("/widget", StaticFiles(directory=widget_dist), name="widget")


__all__ = ["build_deps", "create_app"]
