import pytest

from app.core.rag.chunker import parse_document
from app.providers.sqlite_store import SQLiteChunkStore

from .test_chunker import MENU


@pytest.fixture()
def store(tmp_path):
    db = SQLiteChunkStore(tmp_path / "test.db")
    yield db
    db.close()


def test_replace_document_is_idempotent(store) -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)

    store.replace_document("demo", parsed.document, parsed.chunks)
    store.replace_document("demo", parsed.document, parsed.chunks)

    assert store.count("demo") == len(parsed.chunks)


def test_list_for_tenant_is_ordered_and_tenant_scoped(store) -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)
    other = parse_document(path="en/menu.md", tenant_id="otro", raw=MENU)

    store.replace_document("demo", parsed.document, parsed.chunks)
    store.replace_document("otro", other.document, other.chunks)

    demo_chunks = store.list_for_tenant("demo")
    assert [c.tenant_id for c in demo_chunks] == ["demo"] * len(parsed.chunks)
    assert [c.ordinal for c in demo_chunks] == sorted(c.ordinal for c in demo_chunks)


def test_document_hash_shortcircuits_reindex(store) -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)
    store.replace_document("demo", parsed.document, parsed.chunks)

    assert store.document_hash("es/menu.md") == parsed.document.hash
    assert store.document_hash("no-existe.md") is None


def test_get_returns_chunk_by_id(store) -> None:
    parsed = parse_document(path="es/menu.md", tenant_id="demo", raw=MENU)
    store.replace_document("demo", parsed.document, parsed.chunks)

    target = parsed.chunks[1]
    found = store.get(target.chunk_id)

    assert found is not None
    assert found == target
    assert store.get("c_inexistente") is None


def test_embedding_cache_roundtrip(store) -> None:
    assert store.cached_vector("k1") is None

    store.store_vector("k1", [0.1, 0.2, 0.3])
    assert store.cached_vector("k1") == [0.1, 0.2, 0.3]

    store.store_vector("k1", [0.4])
    assert store.cached_vector("k1") == [0.4]
