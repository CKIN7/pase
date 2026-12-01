"""Contrato del router de intención: lo que el ROUTER_MODEL debe devolver.

Categorías cerradas; el código downstream decide qué hacer con cada una.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["question", "booking", "complaint", "off_topic"]


class IntentOutput(BaseModel):
    """Salida estructurada del router. Nunca ejecuta acciones: solo clasifica."""

    intent: Intent = Field(
        description=(
            "question: pregunta sobre el restaurante (carta, horarios, alérgenos...). "
            "booking: quiere reservar mesa o modificar/consultar una reserva. "
            "complaint: queja o incidencia con la visita o el servicio. "
            "off_topic: cualquier otra cosa."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0, description="seguridad de la clasificación")
    reason: str | None = Field(
        default=None, max_length=200, description="explicación breve, para trazas"
    )
