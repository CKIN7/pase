"""Fixtures de evaluación: turnos grabados para correr el eval sin LLM ni Qdrant.

- `record`: la corrida llama al pipeline real y guarda cada turno en
  `eval/fixtures/<id>.json` (contexto recuperado + propuesta del LLM + validación).
- `replay`: los tests de CI leen el JSON y re-ejecutan la validación determinista.
  Determinista y gratis: mismo fixture → mismo resultado, siempre.

Un fixture expira si cambia el prompt o el corpus; `eval:record` se ejecuta a
propósito para regrabar (cuesta tokens).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "eval" / "fixtures"

from app.core.orchestrator import TurnResolution  # noqa: E402
from app.core.rag.domain import RetrievedChunk  # noqa: E402


def chunk_from_dict(data: dict[str, Any]) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=data["chunk_id"],
        document_id=data["source"],
        tenant_id=data.get("tenant_id", "demo"),
        text=data["text"],
        section=data.get("section") or "",
        score=data.get("score", 0.0),
    )


def chunk_to_dict(chunk: RetrievedChunk) -> dict[str, Any]:
    return {
        "chunk_id": chunk.chunk_id,
        "source": chunk.source,
        "section": chunk.section,
        "text": chunk.text,
        "score": round(chunk.score, 4),
    }


def save_fixture(case_id: str, resolution: TurnResolution, meta: dict[str, Any]) -> Path:
    """Persiste un turno resuelto. El raw del LLM y el validado van separados."""

    validated = resolution.validated
    FIXTURES.mkdir(exist_ok=True)
    model_output = (
        resolution.model_output.model_dump(mode="json") if resolution.model_output else None
    )
    payload = {
        "saved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "meta": meta,
        "answer": resolution.answer,
        "below_threshold": resolution.below_threshold,
        "chunks": [chunk_to_dict(c) for c in resolution.chunks],
        "model_output": model_output,
        "validated": (
            {
                "answer": validated.answer,
                "insufficient": validated.insufficient,
                "unsupported": validated.unsupported,
                "removed_citations": validated.removed_citations,
                "citations": [
                    {"claim": c.claim, "chunk_id": c.chunk_id} for c in validated.citations
                ],
            }
            if validated
            else None
        ),
    }
    path = FIXTURES / f"{case_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_fixture(case_id: str) -> dict[str, Any] | None:
    path = FIXTURES / f"{case_id}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_summary() -> dict[str, Any]:
    """Info mínima de cada fixture para detectar desactualización (prompt, corpus)."""

    summary: dict[str, Any] = {}
    for path in sorted(FIXTURES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        summary[path.stem] = data.get("meta", {})
    return summary
