"""Test de integración contra Qdrant real.

Se salta automáticamente si Qdrant no está disponible (CI sin docker, por ejemplo).
En CI de la fase 6 se convierte en service con healthcheck.
"""

import pytest

from app.providers.qdrant_store import QdrantStore
from app.core.rag.domain import RetrievedChunk

QDRANT_URL = "http://localhost:6333"
TENANT = "test-integration"


def _qdrant_available() -> bool:
    import httpx

    try:
        response = httpx.get(f"{QDRANT_URL}/readyz", timeout=1.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _qdrant_available(), reason="Qdrant no disponible")


async def _fresh_store() -> QdrantStore:
    """Colección limpia por ejecución: el test no depende de estado previo."""

    store = QdrantStore(url=QDRANT_URL, prefix="chunks_test", model_slug="fake", dim=4)
    await store._client.delete_collection(  # noqa: SLF001 - solo para el reset del test
        store.collection_name(TENANT), missing_ok=True
    )
    await store._client.delete_collection(  # noqa: SLF001
        store.collection_name("otro"), missing_ok=True
    )
    await store.ensure_collection(TENANT)
    return store


async def test_upsert_search_and_count_roundtrip() -> None:
    store = await _fresh_store()

    chunks = [
        RetrievedChunk(
            chunk_id=f"t_{i}",
            document_id="es/menu.md",
            tenant_id=TENANT,
            text=f"texto de prueba {i}",
            section="Carta",
            score=0.0,
        )
        for i in range(3)
    ]
    vectors = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0]]

    await store.upsert(TENANT, chunks, vectors)
    assert await store.count(TENANT) == 3

    hits = await store.search(TENANT, [1.0, 0.0, 0.0, 0.0], limit=2)
    assert hits[0].chunk_id == "t_0"
    assert hits[0].text == "texto de prueba 0"
    assert hits[0].source == "menu.md"

    await store.delete_document(TENANT, "es/menu.md")
    assert await store.count(TENANT) == 0


async def test_tenant_filter_isolates_results() -> None:
    store = await _fresh_store()
    await store.ensure_collection("otro")

    chunk = RetrievedChunk(
        chunk_id="t_iso",
        document_id="es/menu.md",
        tenant_id=TENANT,
        text="dato del tenant A",
        section="Carta",
        score=0.0,
    )
    await store.upsert(TENANT, [chunk], [[1.0, 0.0, 0.0, 0.0]])

    hits_other = await store.search("otro", [1.0, 0.0, 0.0, 0.0], limit=10)
    assert hits_other == [], "el filtro por tenant es obligatorio"
