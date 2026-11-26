import pytest

from app.core.rag.domain import Chunk, RetrievedChunk
from app.core.rag.params import RetrievalParams
from app.core.rag.retrieval import RetrievalEngine


class FakeEmbeddings:
    name = "fake"
    model = "fake-embed"
    dim = 4

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self._vectors = vectors

    async def embed_documents(self, texts):
        return [[0.1, 0.2, 0.3, 0.4]] * len(texts)

    async def embed_query(self, text: str) -> list[float]:
        return self._vectors.get(text, [0.0, 0.0, 0.0, 0.0])


class FakeVectorStore:
    name = "fake"

    def __init__(self, results: list) -> None:
        self._results = results

    async def search(self, tenant_id, query_vector, *, limit):
        return self._results[:limit]


class FakeChunkRepo:
    def __init__(self, chunks: list) -> None:
        self._chunks = chunks

    def list_for_tenant(self, tenant_id: str) -> list:
        return self._chunks


@pytest.mark.asyncio
async def test_engine_merges_and_respects_top_final() -> None:
    chunk_a = Chunk(
        chunk_id="c_a",
        document_path="es/menu.md",
        tenant_id="demo",
        ordinal=0,
        text="La paella de marisco cuesta 21,50 EUR",
        breadcrumb="Carta > Paella de marisco",
        seccion="menu",
        idioma="es",
        metadata={},
    )
    chunk_b = Chunk(
        chunk_id="c_b",
        document_path="es/horarios.md",
        tenant_id="demo",
        ordinal=0,
        text="Cerramos los lunes todo el día",
        breadcrumb="Horarios > Cierre semanal",
        seccion="horarios",
        idioma="es",
        metadata={},
    )

    dense = [
        RetrievedChunk(
            chunk_id="c_b",
            document_id="es/horarios.md",
            tenant_id="demo",
            text=chunk_b.text,
            section=chunk_b.breadcrumb,
            score=0.9,
            rank_dense=1,
        ),
        RetrievedChunk(
            chunk_id="c_a",
            document_id="es/menu.md",
            tenant_id="demo",
            text=chunk_a.text,
            section=chunk_a.breadcrumb,
            score=0.6,
            rank_dense=2,
        ),
    ]

    engine = RetrievalEngine(
        embeddings=FakeEmbeddings({"paella": [1.0, 0.0, 0.0, 0.0]}),
        vector_store=FakeVectorStore(dense),
        chunk_repository=FakeChunkRepo([chunk_a, chunk_b]),
        params=RetrievalParams(min_score=0.5, top_final=2),
    )

    result = await engine.retrieve("demo", "paella")

    assert not result.below_threshold
    assert len(result.chunks) == 2
    assert result.chunks[0].chunk_id == "c_b" or result.chunks[0].chunk_id == "c_a"


@pytest.mark.asyncio
async def test_engine_marks_below_threshold_when_dense_is_weak() -> None:
    chunk = Chunk(
        chunk_id="c_a",
        document_path="es/menu.md",
        tenant_id="demo",
        ordinal=0,
        text="algo",
        breadcrumb="a",
        seccion="menu",
        idioma="es",
        metadata={},
    )

    engine = RetrievalEngine(
        embeddings=FakeEmbeddings({"pregunta rara": [0.01, 0.0, 0.0, 0.0]}),
        vector_store=FakeVectorStore(
            [
                RetrievedChunk(
                    chunk_id="c_a",
                    document_id="es/menu.md",
                    tenant_id="demo",
                    text=chunk.text,
                    section=chunk.breadcrumb,
                    score=0.12,
                    rank_dense=1,
                )
            ]
        ),
        chunk_repository=FakeChunkRepo([chunk]),
        params=RetrievalParams(min_score=0.35),
    )

    result = await engine.retrieve("demo", "pregunta rara")

    assert result.below_threshold
    assert result.best_dense_score == pytest.approx(0.12)


@pytest.mark.asyncio
async def test_engine_empty_query_returns_nothing() -> None:
    engine = RetrievalEngine(
        embeddings=FakeEmbeddings({}),
        vector_store=FakeVectorStore([]),
        chunk_repository=FakeChunkRepo([]),
        params=RetrievalParams(),
    )

    result = await engine.retrieve("demo", "   ")

    assert result.below_threshold
    assert result.chunks == []
