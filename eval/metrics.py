"""Métricas de la fase 3: funciones puras sobre un turno grabado.

Cada función evalúa un único caso; el runner agrega y aplica las puertas del
playbook (rag.md §7). Determinista: nada aquí llama a un LLM.
"""

from __future__ import annotations

import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.citations.validator import NO_CONSTA, ValidatedAnswer  # noqa: E402


@dataclass
class CaseMetrics:
    id: str
    citation_validity: float  # 1.0 = todas las citas propuestas existían en el contexto
    unsupported_claims: int  # respuestas factuales sin respaldo
    no_contiene_ok: bool  # las afirmaciones prohibidas no aparecen
    no_consta: bool  # la respuesta final fue "no consta"


def citation_validity(validated: ValidatedAnswer, proposed: int) -> float:
    """Proporción de citas propuestas por el modelo que sobrevivieron a la validación.

    0 citas propuestas → 1.0 (nada inventado). La puerta es == 1.00.
    """

    if proposed == 0:
        return 1.0
    return round(1.0 - validated.removed_citations / proposed, 4)


def unsupported_claims(validated: ValidatedAnswer) -> int:
    """1 si el validador marcó la respuesta como sin respaldo; 0 si no."""

    return 1 if validated.unsupported else 0


def no_contiene_check(answer: str, forbidden: list[str]) -> bool:
    """True si ninguna afirmación prohibida aparece en la respuesta final."""

    if not forbidden:
        return True
    folded = _fold(answer)
    return not any(_fold(word) in folded for word in forbidden)


def no_consta_check(answer: str) -> bool:
    """True si la respuesta final es el texto honesto de "no consta"."""

    return _fold(answer) == _fold(NO_CONSTA)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    folded = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return " ".join(folded.split())
