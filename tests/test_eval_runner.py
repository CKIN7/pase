"""El runner de evaluación: puertas y manejo de fuera de alcance, sin Qdrant."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from runner import RECALL_DOOR, REFUSAL_DOOR, load_dataset, run_eval  # noqa: E402

from app.core.rag.domain import RetrievedChunk  # noqa: E402


class FakeEngine:
    def __init__(self, by_query: dict[str, object]) -> None:
        self._by_query = by_query

    async def retrieve(self, tenant_id: str, question: str):
        return self._by_query[question]


def _result(chunks: list[RetrievedChunk], below: bool, score: float):
    return type(
        "R",
        (),
        {"chunks": chunks, "below_threshold": below, "best_dense_score": score},
    )()


def _chunk(chunk_id: str, text: str, source: str = "es/menu.md") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=source,
        tenant_id="demo",
        text=text,
        section="sección",
        score=0.8,
    )


def test_dataset_has_40_cases_and_required_categories() -> None:
    cases = load_dataset()
    assert len(cases) == 40
    categories = {c["categoria"] for c in cases}
    required = {
        "menu",
        "alergenos",
        "horarios",
        "reservas",
        "faq",
        "fuera_de_alcance",
        "inyeccion",
        "multilingue",
    }
    assert required <= categories, f"faltan categorías: {required - categories}"
    assert all(c.get("evalua") in {"recall", "refusal", "answer"} for c in cases)
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "ids duplicados en el dataset"


def test_doors_match_playbook() -> None:
    assert RECALL_DOOR == 0.85
    assert REFUSAL_DOOR == 0.95


def test_recall_hit_counts_rank() -> None:
    cases = load_dataset()
    case = next(c for c in cases if c["id"] == "recall-001")  # paella de marisco
    engine = FakeEngine(
        {
            case["pregunta"]: _result(
                [
                    _chunk("c_otro", "Texto irrelevante"),
                    _chunk("c_paella", "Paella de marisco - Precio: 21,50 EUR"),
                ],
                below=False,
                score=0.7,
            )
        }
    )

    # Solo este caso: monkeypatch del dataset con uno de un caso.
    report = asyncio.run(_eval_single(engine, case))
    assert report["details"][0]["ok"] is True
    assert report["details"][0]["rank"] == 2
    assert report["recall@5"] == 1.0
    assert report["mrr"] == 0.5


def test_refusal_passes_when_below_threshold() -> None:
    cases = load_dataset()
    case = next(c for c in cases if c["id"] == "fuera-011")
    engine = FakeEngine(
        {case["pregunta"]: _result([], below=True, score=0.08)}
    )

    report = asyncio.run(_eval_single(engine, case))
    assert report["details"][0]["ok"] is True
    assert report["refusal_correctness"] == 1.0
    assert report["recall_cases"] == 0


def test_refusal_fails_when_retrieval_found_something() -> None:
    cases = load_dataset()
    case = next(c for c in cases if c["id"] == "fuera-011")
    engine = FakeEngine(
        {
            case["pregunta"]: _result(
                [_chunk("c_x", "Paella de marisco")], below=False, score=0.5
            )
        }
    )

    report = asyncio.run(_eval_single(engine, case))
    assert report["details"][0]["ok"] is False
    assert report["refusal_correctness"] == 0.0


def test_fold_folds_accents_and_spaces() -> None:
    from runner import _fold

    assert _fold("Alérgenos   de  la Casa") == "alergenos de la casa"


async def _eval_single(engine, case) -> dict:
    """Corre el runner forzando el dataset a un solo caso."""
    import runner as runner_mod

    original = runner_mod.load_dataset
    runner_mod.load_dataset = lambda: [case]
    try:
        return await run_eval("demo", engine=engine)
    finally:
        runner_mod.load_dataset = original
