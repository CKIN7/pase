"""Admin de corpus (fase 6 PR 4).

Fail-closed: sin ADMIN_TOKEN configurado, todo /api/admin responde 403 y
no hay nada que adivinar. Con token, permite ver el estado del corpus de
cada tenant y reindexarlo (el reindex consume la API de embeddings: por
eso va tras token y no en cron).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.api.deps import get_deps
from app.core.errors import ProviderError
from app.core.ports.tenant import TenantDirectory
from app.core.rag.admin import AdminChunkRepository, DocumentInfo
from app.core.rag.chunker import CorpusError
from app.core.rag.ingest import IngestService
from app.deps import Deps

router = APIRouter()

CORPUS_ERROR_STATUS = 422


def _require_admin(
    deps: Deps,
    x_admin_token: str | None,
) -> None:
    configured = deps.settings.admin_token
    if configured is None or not configured.get_secret_value():
        raise HTTPException(
            status_code=403,
            detail={"code": "admin_disabled", "message": "ADMIN_TOKEN no configurado."},
        )
    if x_admin_token != configured.get_secret_value():
        raise HTTPException(
            status_code=403,
            detail={"code": "admin_bad_token", "message": "Token no válido."},
        )


def _admin_repo(deps: Deps) -> AdminChunkRepository:
    assert isinstance(deps.chunk_store, AdminChunkRepository)  # noqa: S101
    return deps.chunk_store


def _tenant_dir(deps: Deps) -> TenantDirectory:
    assert deps.tenant_directory is not None  # noqa: S101
    return deps.tenant_directory


@router.get("/corpus/{tenant_id}", summary="Documentos indexados del tenant")
async def corpus_status(
    tenant_id: str,
    deps: Annotated[Deps, Depends(get_deps)],
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _require_admin(deps, x_admin_token)
    if _tenant_dir(deps).get(tenant_id) is None:
        raise HTTPException(status_code=404, detail={"code": "tenant_unknown"})
    repo = _admin_repo(deps)
    documents: list[DocumentInfo] = repo.documents_for_tenant(tenant_id)
    payload = [
        {
            "path": d.path,
            "hash": d.hash,
            "seccion": d.seccion,
            "idioma": d.idioma,
            "vigente_desde": d.vigente_desde,
            "chunks": d.chunks,
        }
        for d in documents
    ]
    return {
        "tenant_id": tenant_id,
        "documents": payload,
        "chunks_total": sum(d["chunks"] for d in payload),
    }


@router.get("/metrics", summary="Uso y coste: turnos por día/tenant/modelo")
async def metrics(
    deps: Annotated[Deps, Depends(get_deps)],
    days: Annotated[int, Query(ge=1, le=31)] = 7,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _require_admin(deps, x_admin_token)
    if deps.trace_store is None:
        return {"series": []}
    return {"series": deps.trace_store.stats_by_day(days)}


@router.get(
    "/corpus/{tenant_id}/view",
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def corpus_panel() -> HTMLResponse:
    panel = Path(__file__).parent / "templates" / "corpus_panel.html"
    return HTMLResponse(panel.read_text(encoding="utf-8"))


@router.get("/corpus/{tenant_id}/document", summary="Chunks de un documento")
async def document_detail(
    tenant_id: str,
    path: Annotated[str, Query()],
    deps: Annotated[Deps, Depends(get_deps)],
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _require_admin(deps, x_admin_token)
    repo = _admin_repo(deps)
    chunks = [
        {
            "chunk_id": c.chunk_id,
            "ordinal": c.ordinal,
            "breadcrumb": c.breadcrumb,
            "text": c.text,
            "metadata": c.metadata,
        }
        for c in repo.chunks_for_document(tenant_id, path)
    ]
    return {"tenant_id": tenant_id, "path": path, "chunks": chunks}


@router.post(
    "/corpus/{tenant_id}/reindex",
    summary="Reindexa el corpus del tenant (consume embeddings)",
)
async def reindex(
    tenant_id: str,
    deps: Annotated[Deps, Depends(get_deps)],
    force: bool = Query(default=False),
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _require_admin(deps, x_admin_token)
    config = _tenant_dir(deps).get(tenant_id)
    if config is None:
        raise HTTPException(status_code=404, detail={"code": "tenant_unknown"})

    # Reindex: embeddings en caliente (la caché evita llamadas repetidas del
    # mismo texto). Si el proveedor no está configurado, respuesta honesta.
    embeddings = deps.embeddings
    if embeddings is None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "embeddings_disabled",
                "message": "No hay proveedor de embeddings configurado.",
            },
        )
    if deps.vector_store is None:
        raise HTTPException(status_code=503, detail={"code": "vector_store_none"})

    service = IngestService(
        corpus_root=Path(config.corpus_root),
        tenant_id=tenant_id,
        embeddings=embeddings,
        vector_store=deps.vector_store,
        # El store concreto implementa el protocol ChunkWriter del core.
        chunk_store=deps.chunk_store,  # type: ignore[arg-type]
    )
    try:
        report = await service.run(force=force)
    except CorpusError as exc:
        raise HTTPException(status_code=CORPUS_ERROR_STATUS, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "tenant_id": tenant_id,
        "indexed": report.indexed,
        "skipped": report.skipped,
        "chunks": report.chunks,
    }
