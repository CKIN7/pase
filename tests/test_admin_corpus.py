"""Admin de corpus + corpus por tenant (fase 6 PR 4).

- Fail-closed de /api/admin: sin ADMIN_TOKEN, 403 siempre.
- Estados de corpus por tenant (conteo de chunks/documents).
- Reindex offline con embeddings falsos y corpus tmp.
- Ingesta del script CLI resuelve corpus_root por tenant.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.bootstrap import build_deps, create_app
from app.config import Settings
from app.core.rag.domain import Chunk, Document
from app.providers.relational_store import (
    RelationalChunkStore,
)

TOKEN = "secreto-panel"


def _doc(path: str, ordinal: int, tenant: str = "demo") -> Chunk:
    return _hand_chunk(path, ordinal, tenant)


def _hand_chunk(path: str, ordinal: int, tenant: str) -> Chunk:
    return Chunk(
        chunk_id=f"{path}#{ordinal}",
        document_path=path,
        tenant_id=tenant,
        ordinal=ordinal,
        text="texto",
        breadcrumb="Sección",
        seccion="faq",
        idioma="es",
        metadata={},
    )


def _document(path: str) -> Document:
    return Document(
        path=path,
        tenant_id="demo",
        hash=f"hash-{path}",
        seccion="faq",
        idioma="es",
        vigente_desde="2026-01-01",
    )


@dataclass
class FakeVectorStore:
    name = "fake"
    calls: list[str] = field(default_factory=list)

    async def ensure_collection(self, tenant_id: str) -> None:
        self.calls.append(f"ensure:{tenant_id}")

    async def upsert(self, tenant_id: str, chunks: list, vectors: list) -> None:
        self.calls.append(f"upsert:{tenant_id}:{len(chunks)}")

    async def count_zero_vectors(self, tenant_id: str) -> int:
        return 0

    async def count(self, tenant_id: str) -> int:
        return 0


class _FakeEmbed:
    name = "fake"
    model = "fake-embed"
    dim = 4

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0]] * len(texts)

    async def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


def _settings(tmp_path: Path, tenants_json: str = "", token: str | None = TOKEN) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        env="test",
        answer_provider="echo",
        log_level="WARNING",
        admin_token=token,
        tenants_json=tenants_json,
    )


def _store(tmp_path: Path) -> RelationalChunkStore:
    # sqlite:// en memoria: cada hilo de TestClient con su BD vacía — no.
    return RelationalChunkStore(
        create_engine(f"sqlite:///{tmp_path / 'admin.db'}"),
        create_schema=True,
    )


def _client(tmp_path: Path, **kw) -> TestClient:
    settings = _settings(tmp_path, **kw)
    deps = build_deps(settings)
    app = create_app(
        settings=settings,
        deps=replace(
            deps,
            embeddings=_FakeEmbed(),
            vector_store=FakeVectorStore(),
            chunk_store=_store(tmp_path),
        ),
    )
    with TestClient(app) as client:
        return client


class TestAdminFailClosed:
    def test_sin_token_configurado_403_incluso_con_header(self, tmp_path: Path) -> None:
        client = _client(tmp_path, token=None)
        res = client.get("/api/admin/corpus/demo", headers={"X-Admin-Token": "cualquiera"})
        assert res.status_code == 403
        assert res.json()["detail"]["code"] == "admin_disabled"

    def test_con_token_mal_403(self, tmp_path: Path) -> None:
        client = _client(tmp_path)
        res = client.get("/api/admin/corpus/demo", headers={"X-Admin-Token": "mal"})
        assert res.status_code == 403

    def test_con_token_bueno_200(self, tmp_path: Path) -> None:
        client = _client(tmp_path)
        res = client.get("/api/admin/corpus/demo", headers={"X-Admin-Token": TOKEN})
        assert res.status_code == 200
        body = res.json()
        assert body["tenant_id"] == "demo"
        assert body["chunks_total"] == 0


class TestCorpusStatusPorTenant:
    def test_lista_documentos_y_chunks(self, tmp_path: Path) -> None:
        settings = _settings(tmp_path)
        deps = build_deps(settings)
        admin_store = _store(tmp_path)
        admin_store.replace_document("demo", _document("es/menu.md"), [_doc("es/menu.md", 0)])
        admin_store.replace_document(
            "demo",
            _document("es/horarios.md"),
            [_doc("es/horarios.md", 0), _hand_chunk("es/horarios.md", 1, "demo")],
        )
        app = create_app(
            settings=settings,
            deps=replace(
                deps,
                chunk_store=admin_store,
                embeddings=_FakeEmbed(),
                vector_store=FakeVectorStore(),
            ),
        )
        with TestClient(app) as client:
            res = client.get("/api/admin/corpus/demo", headers={"X-Admin-Token": TOKEN})
            body = res.json()
            assert res.status_code == 200
            assert body["chunks_total"] == 3
            paths = {d["path"] for d in body["documents"]}
            assert paths == {"es/menu.md", "es/horarios.md"}

    def test_tenant_desconocido_404(self, tmp_path: Path) -> None:
        client = _client(tmp_path)
        res = client.get("/api/admin/corpus/no-existe", headers={"X-Admin-Token": TOKEN})
        assert res.status_code == 404

    def test_panel_html(self, tmp_path: Path) -> None:
        client = _client(tmp_path)
        res = client.get("/api/admin/corpus/demo/view")
        assert res.status_code == 200
        assert "Corpus de Pase" in res.text


class TestReindexOffline:
    def test_reindex_con_corpus_tmp(self, tmp_path: Path) -> None:
        corpus = tmp_path / "corpus-cazuela"
        (corpus / "es").mkdir(parents=True)
        markdown = (
            "---\nseccion: horarios\nidioma: es\n"
            "vigente_desde: 2026-12-01\n---\n\n"
            "# Horarios\n\nAbrimos comidas 13:00-16:00 y cenas 20:00-23:00.\n"
        )
        (corpus / "es" / "horarios.md").write_text(markdown, encoding="utf-8")
        tenants_json = json.dumps(
            [
                {
                    "tenant_id": "cazuela",
                    "display_name": "La Cazuela",
                    "corpus_root": str(corpus),
                }
            ]
        )
        settings = _settings(tmp_path, tenants_json=tenants_json)
        deps = build_deps(settings)
        store = _store(tmp_path)
        fake_vector = FakeVectorStore()
        app = create_app(
            settings=settings,
            deps=replace(
                deps,
                chunk_store=store,
                vector_store=fake_vector,
                embeddings=_FakeEmbed(),
            ),
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/admin/corpus/cazuela/reindex",
                headers={"X-Admin-Token": TOKEN},
            )
            body = res.json()
            assert res.status_code == 200
            assert body["indexed"] == ["es/horarios.md"]
            assert body["chunks"] >= 1
            # ínidice por tenant, no del default
            assert any(c.startswith("ensure:cazuela") for c in fake_vector.calls)
            assert any(c.startswith("upsert:cazuela") for c in fake_vector.calls)
            # idempotente: si no cambió, skip
            res2 = client.post(
                "/api/admin/corpus/cazuela/reindex",
                headers={"X-Admin-Token": TOKEN},
            )
            assert res2.json()["skipped"] == ["es/horarios.md"]
            assert res2.json()["indexed"] == []

    def test_reindex_sin_embeddings_409(self, tmp_path: Path) -> None:
        settings = _settings(tmp_path)
        deps = build_deps(settings)
        app = create_app(settings=settings, deps=replace(deps, embeddings=None))
        with TestClient(app) as client:
            res = client.post(
                "/api/admin/corpus/demo/reindex",
                headers={"X-Admin-Token": TOKEN},
            )
        # build_deps con answer echo no construye embeddings de verdad
        assert res.status_code == 409

    def test_corpus_root_inexistente_falla_en_arranque(self, tmp_path: Path) -> None:
        from app.core.errors import ConfigurationError
        from app.providers.tenant_registry import parse_tenants

        with pytest.raises(ConfigurationError):
            parse_tenants(
                _settings(
                    tmp_path,
                    tenants_json="[{'tenant_id': 'x', 'corpus_root': '/no/existe'}]",
                )
            )


class TestStoresAdmin:
    def test_documents_y_chunks_en_relational(self, tmp_path: Path) -> None:
        store = _store(tmp_path)
        store.replace_document("demo", _document("es/menu.md"), [_doc("es/menu.md", 0)])
        store.replace_document("otro", _document("en/menu.md"), [_doc("en/menu.md", 0)])
        docs = store.documents_for_tenant("demo")
        assert [d.path for d in docs] == ["es/menu.md"]
        assert docs[0].chunks == 1
        chunks = store.chunks_for_document("demo", "es/menu.md")
        assert len(chunks) == 1
        assert chunks[0].tenant_id == "demo"

    def test_documents_y_chunks_en_sqlite(self, tmp_path: Path) -> None:
        from app.providers.sqlite_store import SQLiteChunkStore

        store = SQLiteChunkStore(tmp_path / "app.db")
        store.replace_document(
            "demo",
            _document("es/menu.md"),
            [_doc("es/menu.md", 0), _hand_chunk("es/menu.md", 1, "demo")],
        )
        docs = store.documents_for_tenant("demo")
        assert docs[0].chunks == 2
        assert len(store.chunks_for_document("demo", "es/menu.md")) == 2


class TestMetricasCoste:
    def test_stats_por_dia_tenant_modelo(self, tmp_path: Path) -> None:
        from datetime import UTC, datetime, timedelta

        from app.core.ports.trace import TurnTrace
        from app.providers.relational_store import RelationalTraceSink

        settings = _settings(tmp_path)
        deps = build_deps(settings)
        sink = RelationalTraceSink(
            create_engine(f"sqlite:///{tmp_path / 'metrics.db'}"),
            create_schema=True,
        )

        def trace(trace_id: str, tenant: str, days: int) -> TurnTrace:
            return TurnTrace(
                trace_id=trace_id,
                message_id=f"m-{trace_id}",
                session_id="s",
                tenant_id=tenant,
                channel="web",
                locale="es",
                kind="rag",
                question="q",
                answer="a",
                below_threshold=False,
                prompt_hash="p",
                model_label="gemini:gemini-3.8-flash",
                created_at=datetime.now(UTC) - timedelta(days=days),
            )

        asyncio.run(sink.record(trace("hoy", "cazuela", 0)))
        asyncio.run(sink.record(trace("ayer", "demo", 1)))
        asyncio.run(sink.record(trace("ayer2", "cazuela", 1)))
        asyncio.run(sink.record(trace("vieja", "demo", 20)))

        app = create_app(
            settings=settings,
            deps=replace(deps, trace_store=sink, chunk_store=sink),
        )
        with TestClient(app) as client:
            res = client.get("/api/admin/metrics?days=7", headers={"X-Admin-Token": TOKEN})
            assert res.status_code == 200
            series = res.json()["series"]
            # solo la ventana de 7 días: 3 grupos (hoy/cazuela, ayer/demo, ayer/cazuela)
            total_turns = sum(s["turns"] for s in series)
            assert total_turns == 3
            assert all(s["model_label"] == "gemini:gemini-3.8-flash" for s in series)
            tenants = {s["tenant_id"] for s in series}
            assert tenants == {"cazuela", "demo"}
