"""Validador de citas: determinista, agnóstico del proveedor.

Reglas (playbook/rag.md §5):
1. Todo chunk_id citado debe estar en el contexto enviado al modelo.
2. Cita inexistente → se elimina y la respuesta se marca parcial.
3. `insufficient_context=true` o cero citas en respuesta factual → "no consta".
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.rag.answer_schema import AnswerOutput, Citation
from app.core.rag.domain import RetrievedChunk

NO_CONSTA = (
    "No lo tengo en la información del restaurante, así que prefiero no inventar. "
    "Puedo ayudarte con la carta, precios, alérgenos, horarios, ubicación y reservas. "
    "Para cualquier otra cosa, contacta directamente con el restaurante."
)


@dataclass(frozen=True)
class ValidatedAnswer:
    answer: str
    citations: list[Citation]
    insufficient: bool
    removed_citations: int
    unsupported: bool


def validate_answer(
    output: AnswerOutput,
    context: list[RetrievedChunk],
    *,
    no_consta_text: str = NO_CONSTA,
) -> ValidatedAnswer:
    allowed = {chunk.chunk_id for chunk in context}

    kept = [c for c in output.citations if c.chunk_id in allowed]
    removed = len(output.citations) - len(kept)

    insufficient = output.insufficient_context or (not output.answer.strip())
    unsupported = (not kept) and not insufficient

    if insufficient:
        return ValidatedAnswer(
            answer=no_consta_text,
            citations=[],
            insufficient=True,
            removed_citations=removed,
            unsupported=False,
        )

    return ValidatedAnswer(
        answer=output.answer.strip(),
        citations=kept,
        insufficient=False,
        removed_citations=removed,
        unsupported=unsupported,
    )
