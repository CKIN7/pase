"""Router de intención: decide a qué caso de uso va cada mensaje.

Dos capas, la misma idea que el retrieval/respuesta:

- **LLM (ROUTER_MODEL):** clasificación con salida estructurada. El `prompt_hash`
  queda en la traza de cada turno para poder atribuir regresiones.
- **Fallback por keywords (determinista, gratis):** si no hay router configurado.
  Conservador: sin señales claras de reserva o queja, deja pasar como pregunta —
  el retrieval y el "no consta" ya saben quedarse callados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import structlog

from app.core.ports.llm import LLMProvider
from app.core.prompts.loader import load_prompt, prompt_hash
from app.core.routing.schema import Intent, IntentOutput

log = structlog.get_logger(__name__)

ROUTER_PROMPT_TASK = "router"
ROUTER_PROMPT_VERSION = "v1.md"

# Palabras con señal fuerte de intención de reserva. En español e inglés.
_BOOKING_RE = re.compile(
    r"\b(reserv\w+|mesa|book\w*|table|reservation\w*|cancel\w*"
    r"|evento\w*|boda\w*|banquete\w*|celebraci\w*|catering)\b",
    re.IGNORECASE,
)
# «¿se puede reservar...?», «¿hacen falta reservas...?» — información, no acción.
_QUESTION_RE = re.compile(
    r"^\s*(¿|what|when|where|how|do|does|is|are|can"
    r"|cual|cu[áa]l|cu[áa]nt|cu[áa]ndo|d[óo]nde|se puede|hacen falta)",
    re.IGNORECASE,
)
_COMPLAINT_RE = re.compile(
    r"\b(queja|horrible|terrible|decepcion\w*|incid\w*"
    r"|hablar con (una persona|el gerente|el responsable)|complaint|manager)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class IntentDecision:
    """Resultado de clasificar un mensaje."""

    intent: Intent
    confidence: float
    reason: str | None = None
    via: str = "router"  # "router" (LLM) | "fallback" (keywords)

    @property
    def wants_booking(self) -> bool:
        return self.intent == "booking"


@dataclass
class IntentRouter:
    """El encargado de sala: escucha y encamina. No cocina ni reserva."""

    llm: LLMProvider | None = None
    _prompt: str = ""
    prompt_hash: str = ""

    def __post_init__(self) -> None:
        self._prompt = load_prompt(ROUTER_PROMPT_TASK, ROUTER_PROMPT_VERSION)
        self.prompt_hash = prompt_hash(self._prompt)

    async def classify(self, text: str, locale: str = "es") -> IntentDecision:
        if self.llm is None:
            return self._fallback(text)

        try:
            output = await self.llm.structured(
                system=self._prompt,
                user=f"[idioma={locale}] Mensaje del cliente: {text}",
                schema_model=IntentOutput,
                temperature=0.0,
            )
        except Exception as exc:  # noqa: BLE001 - el router no puede tumbar el turno
            log.warning("router.llm_failed", error=str(exc))
            return self._fallback(text)

        # Out of range confidences → cap; el schema ya acota, defensa en profundidad.
        confidence = min(max(output.confidence, 0.0), 1.0)
        log.info(
            "router.classified",
            intent=output.intent,
            confidence=round(confidence, 2),
            via="router",
        )
        return IntentDecision(
            intent=output.intent,
            confidence=confidence,
            reason=output.reason,
            via="router",
        )

    def _fallback(self, text: str) -> IntentDecision:
        """Sin LLM configurado: keywords baratas y conservadoras."""

        if _COMPLAINT_RE.search(text):
            return IntentDecision("complaint", 0.7, "keyword de queja", via="fallback")
        if _BOOKING_RE.search(text) and not _QUESTION_RE.match(text):
            return IntentDecision("booking", 0.7, "keyword de reserva", via="fallback")
        return IntentDecision("question", 0.5, "sin señales claras", via="fallback")
