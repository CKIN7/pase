from app.bootstrap import create_app
from app.config import Settings
from app.core.ports.llm import REQUIRED_FOR_ANSWER
from app.core.rag.domain import Chunk, RetrievedChunk
from app.core.rag.params import DEFAULT_PARAMS
from app.core.rag.retrieval import RetrievalEngine
from app.deps import Deps
from app.providers.echo import EchoLLM
from app.providers.registry import build_llm

from .test_retrieval_engine import FakeChunkRepo, FakeEmbeddings, FakeVectorStore


def _deps(settings: Settings) -> Deps:
    llm = build_llm(
        settings,
        role="answer",
        provider_name="echo",
        model="echo-test",
        required=REQUIRED_FOR_ANSWER,
    )
    from app.core.orchestrator import Orchestrator

    chunk = Chunk(
        chunk_id="c_paella",
        document_path="es/menu.md",
        tenant_id="demo",
        ordinal=0,
        text="La paella de marisco cuesta 21,50 EUR",
        breadcrumb="Carta > Paella de marisco",
        seccion="menu",
        idioma="es",
        metadata={},
    )
    retrieval = RetrievalEngine(
        embeddings=FakeEmbeddings({"paella": [1.0, 0.0, 0.0, 0.0]}),
        vector_store=FakeVectorStore(
            [
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_path,
                    tenant_id=chunk.tenant_id,
                    text=chunk.text,
                    section=chunk.breadcrumb,
                    score=0.92,
                    rank_dense=1,
                )
            ]
        ),
        chunk_repository=FakeChunkRepo([chunk]),
        params=DEFAULT_PARAMS,
    )
    return Deps(
        settings=settings,
        llm=llm,
        orchestrator=Orchestrator(settings=settings, llm=llm),
        retrieval=retrieval,
    )


def test_search_returns_merged_chunks() -> None:
    settings = Settings(
        _env_file=None,
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
        default_tenant="demo",
    )
    from fastapi.testclient import TestClient

    app = create_app(settings=settings, deps=_deps(settings))
    with TestClient(app) as client:
        response = client.get("/api/search", params={"q": "paella"})

    assert response.status_code == 200
    body = response.json()
    assert body["tenant_id"] == "demo"
    assert body["below_threshold"] is False
    assert body["chunks"][0]["chunk_id"] == "c_paella"
    assert body["chunks"][0]["source"] == "menu.md"
    assert body["chunks"][0]["rank_dense"] == 1


def test_search_without_embeddings_is_503_with_guidance() -> None:
    settings = Settings(
        _env_file=None,
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
    )
    llm = EchoLLM("echo-test")
    from app.core.orchestrator import Orchestrator

    deps = Deps(
        settings=settings,
        llm=llm,
        orchestrator=Orchestrator(settings=settings, llm=llm),
        retrieval=None,
    )
    from fastapi.testclient import TestClient

    app = create_app(settings=settings, deps=deps)
    with TestClient(app) as client:
        response = client.get("/api/search", params={"q": "paella"})

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["error"]["code"] == "retrieval_unavailable"


def test_search_validates_query_length() -> None:
    settings = Settings(
        _env_file=None,
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
    )
    from fastapi.testclient import TestClient

    app = create_app(settings=settings, deps=_deps(settings))
    with TestClient(app) as client:
        assert client.get("/api/search", params={"q": ""}).status_code == 422
        long_query = "x" * 501
        assert client.get("/api/search", params={"q": long_query}).status_code == 422
