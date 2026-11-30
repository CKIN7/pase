"""Runner de evaluación (fase 3): recall@5, mrr y refusal sobre el dataset dorado.

Modos por caso (campo `evalua`):
- `recall`: la recuperación debe traer el chunk esperado al top-5.
- `refusal`: fuera de alcance → el umbral debe disparar (sin chunks relevantes).
- `answer`: exige respuestas del LLM con citas; se evalúa con fixtures (PR 3).

Fase 3: la puerta formal es recall@5 >= 0.85 con 40 casos. baseline.json llega
con el runner completo (PR 2); fixtures con el PR 3.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import get_settings  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.core.rag.params import DEFAULT_PARAMS  # noqa: E402
from app.core.rag.retrieval import RetrievalEngine  # noqa: E402
from app.logging import configure_logging  # noqa: E402
from app.providers.registry import build_cached_embeddings, build_vector_store  # noqa: E402
from app.providers.sqlite_store import SQLiteChunkStore  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "eval" / "dataset.jsonl"

RECALL_DOOR = 0.85  # puerta del playbook (rag.md §7)
REFUSAL_DOOR = 0.95


def load_dataset() -> list[dict[str, Any]]:
    if not DATASET.is_file():
        raise SystemExit(f"no existe {DATASET}")
    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(cases) < 40:
        raise SystemExit("el dataset de fase 3 debe tener al menos 40 casos")
    return cases


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    folded = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return " ".join(folded.split())


def _hit(chunk_text: str, section: str, words: list[str]) -> bool:
    haystack = _fold(chunk_text)
    return any(_fold(word) in haystack for word in words)


async def run_eval(
    tenant_id: str, engine: RetrievalEngine | None = None
) -> dict[str, Any]:
    """engine inyectable para tests; None construye el real contra Qdrant + Gemini."""

    if engine is None:
        settings = get_settings()
        configure_logging("WARNING", json_logs=False)

        cache = SQLiteChunkStore(settings.database_url.removeprefix("sqlite:///"))
        embeddings = build_cached_embeddings(settings, cache)
        if embeddings is None:
            raise SystemExit(
                "eval: no hay embeddings configurados. Define GEMINI_API_KEY en .env "
                "y ejecuta poe ingest antes de evaluar."
            )

        engine = RetrievalEngine(
            embeddings=embeddings,
            vector_store=build_vector_store(settings),
            chunk_repository=cache,
            params=DEFAULT_PARAMS,
        )

    cases = load_dataset()
    details: list[dict] = []
    recall_hits: list[bool] = []
    recall_ranks: list[int] = []
    refusal_hits: list[bool] = []

    for case in cases:
        expected = case["esperado"]
        kind = case.get("evalua", "recall")
        result = await engine.retrieve(tenant_id, case["pregunta"])
        top = result.chunks
        top_words = [chunk.text for chunk in top[:5]]

        detail: dict[str, Any] = {
            "id": case["id"],
            "evalua": kind,
            "best_dense_score": round(result.best_dense_score, 4),
            "top_sources": [chunk.source for chunk in top[:3]],
        }

        if kind == "refusal":
            # Éxito: nada relevante en el corpus → el umbral dispara y el chat
            # responde "no consta" sin LLM.
            ok = result.below_threshold
            refusal_hits.append(ok)
            detail["ok"] = ok
        elif kind == "answer":
            # La recuperación es condición necesaria, no la métrica: estos casos
            # se puntúan por cita/afirmación con fixtures (PR 3).
            detail["ok"] = any(
                _hit(text, expected["seccion"], expected.get("palabras", []))
                for text in top_words
            )
        else:
            rank = 0
            for i, chunk in enumerate(top[:5], start=1):
                if _hit(chunk.text, expected["seccion"], expected.get("palabras", [])):
                    rank = i
                    break
            ok = rank > 0
            recall_hits.append(ok)
            recall_ranks.append(rank)
            detail["ok"] = ok
            detail["rank"] = rank

        details.append(detail)

    n_recall = len(recall_hits)
    recall_at_5 = (sum(recall_hits) / n_recall) if n_recall else 0.0
    mrr = (sum(1 / r if r else 0.0 for r in recall_ranks) / n_recall) if n_recall else 0.0
    n_refusal = len(refusal_hits)
    refusal = (sum(refusal_hits) / n_refusal) if n_refusal else 1.0

    return {
        "recall@5": round(recall_at_5, 4),
        "mrr": round(mrr, 4),
        "refusal_correctness": round(refusal, 4),
        "cases": len(cases),
        "recall_cases": n_recall,
        "refusal_cases": n_refusal,
        "details": details,
    }


def main() -> int:
    # La consola de Windows usa cp1252 y no imprime ✓/✗.
    if sys.stdout.encoding and sys.stdout.encoding.lower() not in {"utf-8", "utf8"}:
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluación del dataset dorado")
    args = parser.parse_args()
    del args

    try:
        report = asyncio.run(run_eval(get_settings().default_tenant))
    except AppError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1

    print(
        f"recall@5 = {report['recall@5']} ({report['recall_cases']} casos) · "
        f"mrr = {report['mrr']} · "
        f"refusal = {report['refusal_correctness']} ({report['refusal_cases']} casos)"
    )
    for detail in report["details"]:
        mark = "✓" if detail["ok"] else "✗"
        sources = ", ".join(detail["top_sources"]) or "—"
        rank = f" rank={detail['rank']}" if "rank" in detail else ""
        print(f" {mark} {detail['id']:12}{rank} score={detail['best_dense_score']:<7} {sources}")

    failures: list[str] = []
    if report["recall@5"] < RECALL_DOOR:
        failures.append(f"recall@5 {report['recall@5']} < puerta {RECALL_DOOR}")
    if report["refusal_correctness"] < REFUSAL_DOOR:
        failures.append(
            f"refusal_correctness {report['refusal_correctness']} < puerta {REFUSAL_DOOR}"
        )
    if failures:
        for failure in failures:
            print(f"PUERTA FALLADA: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
