"""Trazas de auditoría y panel (fase 6 PR 3).

Regla 0 del playbook: cada respuesta es auditable. El sink guarda el turno
con sus citas; el panel las deja visibles sin tocar una base de datos a
mano. 100% offline.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.bootstrap import build_deps, create_app
from app.config import Settings
from app.core.orchestrator import Orchestrator
from app.core.ports.trace import TurnTrace
from app.providers.relational_store import RelationalTraceSink


class TestTraceSink:
    def test_record_y_get_trace_roundtrip(self) -> None:
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)
        trace = TurnTrace(
            trace_id="abc",
            message_id="m1",
            session_id="s1",
            tenant_id="demo",
            channel="web",
            locale="es",
            kind="rag",
            question="¿Tenéis terraza?",
            answer="Sí, con vistas. Cita de ubicacion.md",
            below_threshold=False,
            citations=[
                {
                    "chunk_id": "corpus/es/ubicacion.md#3",
                    "source": "ubicacion.md",
                    "section": "Ubicación > Terraza",
                    "snippet": "terraza elevada",
                }
            ],
            removed_citations=1,
            prompt_hash="h1234",
            model_label="echo:echo-test",
        )
        asyncio.run(sink.record(trace))

        detail = sink.get_trace("abc")
        assert detail is not None
        assert detail["kind"] == "rag"
        assert detail["citations"][0]["source"] == "ubicacion.md"
        assert detail["removed_citations"] == 1
        assert detail["prompt_hash"] == "h1234"
        assert sink.get_trace("no-existe") is None

    def test_list_traces_filtra_por_tenant_y_kind(self) -> None:
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)

        def trace(trace_id: str, tenant: str, kind: str) -> TurnTrace:
            return TurnTrace(
                trace_id=trace_id,
                message_id=f"m-{trace_id}",
                session_id="s1",
                tenant_id=tenant,
                channel="web",
                locale="es",
                kind=kind,
                question="q",
                answer="a",
                below_threshold=False,
            )

        asyncio.run(sink.record(trace("t1", "demo", "rag")))
        asyncio.run(sink.record(trace("t2", "cazuela", "booking")))
        asyncio.run(sink.record(trace("t3", "demo", "handoff")))
        asyncio.run(sink.record(trace("t4", "demo", "rag")))

        demo_rag = sink.list_traces(tenant_id="demo", kind="rag")
        assert [t["trace_id"] for t in demo_rag] == ["t4", "t1"]  # desc por fecha
        assert sink.list_traces(tenant_id="cazuela")[0]["kind"] == "booking"

    def test_list_vacio_sin_traces_activos(self) -> None:
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)
        assert sink.list_traces() == []


class TestOrquestadorTrazando:
    def test_stream_guarda_la_traza_con_citas(self) -> None:
        from app.core.rag.answer_schema import AnswerOutput, Citation
        from tests.test_orchestrator_stream import (  # noqa: E402
            RETRIEVED,
            TERRAZA_CHUNK,
            FakeChunkRepo,
            FakeEmbeddings,
            FakeLLMStructured,
            FakeVectorStore,
            _collect,
            _inbound,
        )

        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
        )
        llm = FakeLLMStructured(
            AnswerOutput(
                answer=f"Sí, terraza. {TERRAZA_CHUNK.text}",
                citations=[
                    Citation(
                        claim=TERRAZA_CHUNK.text[:80],
                        chunk_id=TERRAZA_CHUNK.chunk_id,
                    )
                ],
            )
        )
        from app.core.rag.retrieval import RetrievalEngine

        engine = RetrievalEngine(
            embeddings=FakeEmbeddings(),
            vector_store=FakeVectorStore([RETRIEVED]),
            chunk_repository=FakeChunkRepo([TERRAZA_CHUNK]),
        )
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)
        orch = Orchestrator(settings=settings, llm=llm, retrieval=engine, trace_sink=sink)

        events = asyncio.run(_collect(orch.stream_reply(_inbound())))
        assert events[-1].type == "done"

        stored = sink.list_traces(tenant_id="demo", kind="rag")
        assert len(stored) == 1
        detail = sink.get_trace(stored[0]["trace_id"])
        assert detail is not None
        assert "terraza" in detail["question"].lower()
        assert detail["citations"], "la respuesta citada debe dejar sus fuentes"
        assert detail["citations"][0]["chunk_id"] == TERRAZA_CHUNK.chunk_id

    def test_error_queda_trazado(self) -> None:
        from tests.test_orchestrator_stream import _collect, _inbound

        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            log_level="WARNING",
        )

        class ExplodingLLM:
            name = "fake"
            model = "fake"

            async def structured(self, **kw: Any) -> Any:  # noqa: ANN401
                raise RuntimeError("reventó")

        # Con retrieval activo, resolver llega a llamar al LLM y ahí reventamos.
        from app.core.rag.retrieval import RetrievalEngine
        from tests.test_orchestrator_stream import (  # noqa: E402
            RETRIEVED,
            TERRAZA_CHUNK,
            FakeChunkRepo,
            FakeEmbeddings,
            FakeVectorStore,
        )

        engine = RetrievalEngine(
            embeddings=FakeEmbeddings(),
            vector_store=FakeVectorStore([RETRIEVED]),
            chunk_repository=FakeChunkRepo([TERRAZA_CHUNK]),
        )
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)
        orch = Orchestrator(
            settings=settings,
            llm=ExplodingLLM(),
            retrieval=engine,
            trace_sink=sink,
        )

        events = asyncio.run(_collect(orch.stream_reply(_inbound())))
        assert events[-1].type == "error"

        stored = sink.list_traces(kind="error")
        assert len(stored) == 1
        detail = sink.get_trace(stored[0]["trace_id"])
        assert detail is not None
        assert detail["error_code"] == "internal_error"


class TestApiTraces:
    def _client(self) -> TestClient:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            log_level="WARNING",
        )
        deps = build_deps(settings)
        app = create_app(settings=settings, deps=deps)
        with TestClient(app) as test_client:
            return test_client

    def test_panel_html_sirve(self) -> None:
        client = self._client()
        response = client.get("/api/traces/view")
        assert response.status_code == 200
        assert "Trazas de Pase" in response.text
        assert "/api/traces" in response.text  # el JS del panel

    def test_list_traces_endpoint(self) -> None:
        client = self._client()
        response = client.get("/api/traces?tenant=demo")
        assert response.status_code == 200
        assert "traces" in response.json()
