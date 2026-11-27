"""El vector nulo que ocurrió en producción local: coseno 0 con todo, sin error.

Historia real: la caché guardó vectores correctos, Qdrant terminó con vectores cero
(apagado poco limpio de Docker). La rama densa daba score 0.0 con cualquier pregunta
y el BM25 lo tapaba. Este test fija el comportamiento esperado de la verificación.
"""

import pytest

from app.core.errors import ProviderError
from app.core.rag.ingest import IngestService


class FakeEmbeddings:
    name = "fake"
    model = "fake-embed"
    dim = 4

    async def embed_documents(self, texts):
        return [[0.1, 0.2, 0.3, 0.4]] * len(texts)

    async def embed_query(self, text):
        return [0.1, 0.2, 0.3, 0.4]


class FakeVectorStore:
    name = "fake"

    def __init__(self, zero_vectors: int) -> None:
        self._zero_vectors = zero_vectors
        self.calls = []

    async def ensure_collection(self, tenant_id: str) -> None:
        pass

    async def upsert(self, tenant_id, chunks, vectors) -> None:
        self.calls.append(len(chunks))

    async def count_zero_vectors(self, tenant_id: str) -> int:
        return self._zero_vectors

    async def count(self, tenant_id: str) -> int:
        return 2


class FakeChunkWriter:
    def __init__(self) -> None:
        self.hashes: dict[str, str] = {}

    def document_hash(self, path: str) -> str | None:
        return self.hashes.get(path)

    def replace_document(self, tenant_id: str, document, chunks) -> None:
        self.hashes[document.path] = document.hash


DOC = """---
seccion: menu
idioma: es
---

# Carta

## Raciones

### Plato de prueba
- Precio: 10,00 EUR

Descripción del plato de prueba con más texto para pasar el mínimo del chunk.
"""


def _service(tmp_path, zero_vectors: int) -> IngestService:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "es").mkdir()
    (corpus / "es" / "menu.md").write_text(DOC, encoding="utf-8")
    return IngestService(
        corpus_root=corpus,
        tenant_id="demo",
        embeddings=FakeEmbeddings(),
        vector_store=FakeVectorStore(zero_vectors),
        chunk_store=FakeChunkWriter(),
    )


@pytest.mark.asyncio
async def test_ingest_fails_when_index_has_zero_vectors(tmp_path) -> None:
    service = _service(tmp_path, zero_vectors=1)

    with pytest.raises(ProviderError, match="vectores nulos"):
        await service.run()


@pytest.mark.asyncio
async def test_ingest_passes_when_index_is_healthy(tmp_path) -> None:
    service = _service(tmp_path, zero_vectors=0)

    report = await service.run()

    assert report.indexed == ["es/menu.md"]
    assert report.chunks == 1
