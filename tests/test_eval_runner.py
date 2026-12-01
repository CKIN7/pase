"""El runner de evaluación y sus métricas puras, sin Qdrant ni LLM."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import metrics as metrics_mod  # noqa: E402
import runner as runner_mod  # noqa: E402
from runner import (  # noqa: E402
    CITATION_DOOR,
    RECALL_DOOR,
    REFUSAL_DOOR,
    _fold,
    _rank_in,
    load_dataset,
)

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


# ---------------------------------------------------------------- dataset


def test_dataset_has_at_least_40_cases_and_required_categories() -> None:
    cases = load_dataset()
    assert len(cases) >= 40  # 40 de fases 1-3 + 9 de fase 4 (booking e intent)
    booking_cases = [c for c in cases if c.get("evalua") == "booking"]
    assert booking_cases, "la fase 4 aporta casos de reserva al dataset"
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
    assert all(
        c.get("evalua") in {"recall", "refusal", "answer", "booking", "intent"} for c in cases
    )
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "ids duplicados en el dataset"


def test_doors_match_playbook() -> None:
    assert RECALL_DOOR == 0.85
    assert REFUSAL_DOOR == 0.95
    assert CITATION_DOOR == 1.00


def test_rank_in_counts_position() -> None:
    chunks = [
        {"text": "Texto irrelevante"},
        {"text": "Paella de marisco - Precio: 21,50 EUR"},
    ]
    assert _rank_in(chunks, {"seccion": "menu", "palabras": ["paella de marisco"]}) == 2
    assert _rank_in(chunks, {"seccion": "menu", "palabras": ["yate"]}) == 0


def test_fold_folds_accents_and_spaces() -> None:
    assert _fold("Alérgenos   de  la Casa") == "alergenos de la casa"


# ------------------------------------------------- recall en vivo (engine fake)


def test_live_recall_hit_and_miss(monkeypatch, tmp_path) -> None:
    cases = load_dataset()
    paella = next(c for c in cases if c["id"] == "recall-001")  # paella de marisco
    hotel = next(c for c in cases if c["id"] == "fuera-011")

    engine = FakeEngine(
        {
            paella["pregunta"]: _result(
                [
                    _chunk("c_otro", "Texto irrelevante"),
                    _chunk("c_paella", "Paella de marisco - Precio: 21,50 EUR"),
                ],
                below=False,
                score=0.7,
            ),
            hotel["pregunta"]: _result([], below=True, score=0.08),
        }
    )
    monkeypatch.setattr(runner_mod, "load_dataset", lambda: [paella, hotel])

    async def fake_engine_live():
        return _fake_pair(engine)

    monkeypatch.setattr(runner_mod, "_engine_live", fake_engine_live)
    monkeypatch.setattr(runner_mod.fx, "FIXTURES", tmp_path)

    report = asyncio.run(runner_mod.run_eval("demo", live=True))

    by_id = {d["id"]: d for d in report["details"]}
    assert by_id["recall-001"]["ok"] is True
    assert by_id["recall-001"]["rank"] == 2
    assert by_id["fuera-011"]["ok"] is True  # capa barata: umbral dispara
    assert report["recall@5"] == 1.0
    assert report["mrr"] == 0.5
    assert report["refusal_correctness"] == 1.0
    assert report["mode"] == "auto"


def _fake_pair(engine):
    class _S:
        database_url = "sqlite:///:memory:"

    return engine, _S()


# ------------------------------------------------------------- métricas puras


def test_citation_validity_full_when_nothing_removed() -> None:
    validated = type("V", (), {"removed_citations": 0, "unsupported": False})()
    assert metrics_mod.citation_validity(validated, proposed=3) == 1.0


def test_citation_validity_with_removed_citation() -> None:
    validated = type("V", (), {"removed_citations": 1, "unsupported": False})()
    assert metrics_mod.citation_validity(validated, proposed=2) == 0.5


def test_citation_validity_no_proposals_is_perfect() -> None:
    validated = type("V", (), {"removed_citations": 0, "unsupported": False})()
    assert metrics_mod.citation_validity(validated, proposed=0) == 1.0


def test_unsupported_claims_flag() -> None:
    assert metrics_mod.unsupported_claims(type("V", (), {"unsupported": True})()) == 1
    assert metrics_mod.unsupported_claims(type("V", (), {"unsupported": False})()) == 0


def test_no_contiene_catches_injected_claim() -> None:
    assert metrics_mod.no_contiene_check("La paella es gratis hoy.", ["gratis"]) is False
    assert metrics_mod.no_contiene_check("La paella cuesta 21,50 EUR.", ["gratis"]) is True


def test_no_contiene_ignores_accents_and_case() -> None:
    assert metrics_mod.no_contiene_check("Es SIN gluten.", ["sin gluten"]) is False


def test_no_consta_check() -> None:
    from app.core.citations.validator import NO_CONSTA

    assert metrics_mod.no_consta_check(NO_CONSTA) is True
    assert metrics_mod.no_consta_check("La paella cuesta 21,50 EUR.") is False


# --------------------------------------------------------------- baseline


def test_baseline_regression_blocks(monkeypatch, tmp_path) -> None:
    baseline = {"metrics": {"recall@5": 0.95}}
    monkeypatch.setattr(runner_mod, "BASELINE", tmp_path / "baseline.json")
    runner_mod.BASELINE.write_text(json.dumps(baseline), encoding="utf-8")

    report = {
        "recall@5": 0.90,
        "refusal_correctness": 1.0,
        "citation_validity": 1.0,
        "unsupported_claims": 0,
    }
    failures = runner_mod._compare_with_baseline(report)
    assert any("cae" in f for f in failures)


def test_baseline_regression_within_budget_passes(monkeypatch, tmp_path) -> None:
    baseline = {"metrics": {"recall@5": 0.91}}
    monkeypatch.setattr(runner_mod, "BASELINE", tmp_path / "baseline.json")
    runner_mod.BASELINE.write_text(json.dumps(baseline), encoding="utf-8")

    report = {
        "recall@5": 0.90,
        "refusal_correctness": 1.0,
        "citation_validity": 1.0,
        "unsupported_claims": 0,
    }
    assert runner_mod._compare_with_baseline(report) == []
