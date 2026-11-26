"""Runner de evaluación de fase 1: recall@5 sobre el dataset dorado.

Fase 1: mide solo recuperación (los embeddings se calculan una vez y quedan en caché).
La fase 3 formaliza puertas, fixtures y baseline completo.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import unicodedata
from pathlib import Path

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


def load_dataset() -> list[dict]:
    if not DATASET.is_file():
        raise SystemExit(f"no existe {DATASET}")
    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(cases) < 10:
        raise SystemExit("el dataset debe tener al menos 10 casos")
    return cases


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    folded = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return " ".join(folded.split())


def _hit(chunk_text: str, section: str, words: list[str]) -> bool:
    haystack = _fold(chunk_text)
    return any(_fold(word) in haystack for word in words)


async def run_eval(tenant_id: str) -> dict:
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
    hits: list[bool] = []
    details: list[dict] = []

    for case in cases:
        result = await engine.retrieve(tenant_id, case["pregunta"])
        expected = case["esperado"]
        top = result.chunks
        hit = any(_hit(chunk.text, expected["seccion"], expected["palabras"]) for chunk in top[:5])
        hits.append(hit)
        details.append(
            {
                "id": case["id"],
                "hit": hit,
                "best_dense_score": round(result.best_dense_score, 4),
                "top_sources": [chunk.source for chunk in top[:3]],
            }
        )

    recall_at_5 = sum(hits) / len(hits)
    return {
        "recall@5": round(recall_at_5, 4),
        "cases": len(cases),
        "details": details,
    }


def main() -> int:
    # La consola de Windows usa cp1252 y no imprime ✓/✗.
    if sys.stdout.encoding and sys.stdout.encoding.lower() not in {"utf-8", "utf8"}:
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluación de recall@5")
    parser.parse_args()

    settings = get_settings()
    try:
        report = asyncio.run(run_eval(settings.default_tenant))
    except AppError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1

    print(f"recall@5 = {report['recall@5']} ({report['cases']} casos)")
    for detail in report["details"]:
        mark = "✓" if detail["hit"] else "✗"
        sources = ", ".join(detail["top_sources"]) or "—"
        print(f" {mark} {detail['id']:12} score={detail['best_dense_score']:<7} {sources}")

    threshold = 0.75
    if report["recall@5"] < threshold:
        print(f"\nrecall@5 < {threshold}: revisar chunking o retrieval.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
