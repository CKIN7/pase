"""Composition root: el único lugar que instancia dependencias."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.routers import chat, health, search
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
from app.providers.registry import (
    build_cached_embeddings,
    build_llm,
    build_router_llm,
    build_scheduling_for_tenant,
    build_vector_store,
)
from app.providers.sqlite_booking_store import SQLiteBookingStore
from app.providers.sqlite_store import SQLiteChunkStore
from app.providers.tenant_registry import SettingsTenantDirectory, parse_tenants


def build_deps(settings: Settings) -> Deps:
    llm = build_llm(
        settings,
        role="answer",
        provider_name=settings.answer_provider,
        model=settings.answer_model,
        required=REQUIRED_FOR_ANSWER,
    )

    chunk_store = SQLiteChunkStore(settings.database_url.removeprefix("sqlite:///"))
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

    store = SQLiteBookingStore(settings.database_url.removeprefix("sqlite:///"))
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

    return Deps(
        settings=settings,
        llm=llm,
        orchestrator=Orchestrator(
            settings=settings,
            llm=llm,
            retrieval=retrieval,
            router=IntentRouter(llm=build_router_llm(settings)),
            booking_factory=booking_factory,
        ),
        retrieval=retrieval,
        router=IntentRouter(llm=build_router_llm(settings)),
        booking_factory=booking_factory,
        tenant_directory=directory,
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
    return app


__all__ = ["build_deps", "create_app"]
