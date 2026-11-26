from app.core.rag.bm25 import BM25Index, tokenize
from app.core.rag.domain import Chunk
from app.core.rag.fusion import rrf_merge
from app.core.rag.params import DEFAULT_PARAMS


def _chunk(cid: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=cid,
        document_path="es/menu.md",
        tenant_id="demo",
        ordinal=0,
        text=text,
        breadcrumb=text[:20],
        seccion="menu",
        idioma="es",
        metadata={},
    )


def test_tokenize_folds_accents_and_case() -> None:
    assert tokenize("Tiramisú de la CARTA") == ["tiramisu", "de", "la", "carta"]


def test_bm25_ranks_relevant_chunk_first() -> None:
    chunks = [
        _chunk("c_1", "El flan de huevo casero lleva huevo y lácteos."),
        _chunk("c_2", "La paella de marisco lleva caldo de marisco y gamba roja."),
        _chunk("c_3", "El horario de cenas es de 20:00 a 23:30."),
    ]
    index = BM25Index(chunks)

    hits = index.search("paella de marisco", limit=3)

    ids = [index for index, _ in hits]
    assert ids[0] == 1, "el chunk de paella encabeza"
    assert len(ids) == 3, "los tres aparecen: la palabra 'de' los empata"
    assert ids.index(1) == 0


def test_rrf_merge_prefirms_chunks_in_both_branches() -> None:
    dense = [
        _chunk("c_a", "a").as_retrieved(0.9),
        _chunk("c_b", "b").as_retrieved(0.8),
        _chunk("c_c", "c").as_retrieved(0.7),
    ]
    sparse = [
        _chunk("c_b", "b").as_retrieved(5.0),
        _chunk("c_d", "d").as_retrieved(4.0),
        _chunk("c_a", "a").as_retrieved(3.0),
    ]

    merged = rrf_merge(dense, sparse, rrf_k=60, top_final=3)

    ids = [c.chunk_id for c in merged]
    # c_b: rank 2 en ambas ramas → mayor suma. c_a y c_b comparten protagonismo.
    assert ids[0] == "c_b"
    assert set(ids) == {"c_a", "c_b", "c_d"}, "los de una sola rama también pueden entrar"
    assert len(merged) == 3


def test_rrf_merge_limits_to_top_final() -> None:
    dense = [_chunk(f"c_{i}", f"text {i}").as_retrieved(1.0) for i in range(10)]
    merged = rrf_merge(dense, [], rrf_k=60, top_final=6)

    assert len(merged) == 6


def test_params_collection_name_includes_model_and_dim() -> None:
    name = DEFAULT_PARAMS.collection_name("demo", "gemini/embedding-001", 768)

    assert name == "chunks_demo_gemini_embedding-001_768"
