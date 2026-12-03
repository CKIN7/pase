"""Contrato del adaptador GeminiLLM (live; requiere GEMINI_API_KEY)."""

import asyncio
import unicodedata

import pytest

from app.core.ports.llm import Message
from app.core.rag.answer_schema import AnswerOutput
from app.providers.gemini.llm import GeminiLLM

pytestmark = pytest.mark.contract


def _llm() -> GeminiLLM:
    # Igual que el arranque real: la clave sale de .env vía pydantic-settings.
    from app.config import Settings

    settings = Settings()
    if not (settings.gemini_api_key and settings.gemini_api_key.get_secret_value()):
        pytest.skip("GEMINI_API_KEY no definida")
    return GeminiLLM(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.answer_model,
    )


PROMPT = "Responde solo con JSON según el esquema."
USER = """[idioma=es] Pregunta del cliente: ¿Qué alérgenos tiene el tiramisú?

Contexto recuperado:
[c_c1 | fuente: es/menu.md | sección: Carta > Postres > Tiramisú de la casa]
Tiramisú de la casa

Tiramisú clásico con bizcocho de soletilla, mascarpone y café.
- Precio: 6,50 EUR
- Alérgenos: gluten, huevo, lácteos
"""


def test_structured_output_respects_schema() -> None:
    llm = _llm()

    output = asyncio.run(llm.structured(system=PROMPT, user=USER, schema_model=AnswerOutput))

    assert isinstance(output, AnswerOutput)

    # El contrato es el schema + citas; el vocabulario exacto lo elige el
    # modelo (derivada observada: "tiramisú/tiramisa", "alérgenos/alargenos").
    def _normalize(answer_text: str) -> str:
        return unicodedata.normalize("NFKD", answer_text.lower()).encode("ascii", "ignore").decode()

    assert "tiramisu" in _normalize(output.answer)
    assert "alergenos" in _normalize(output.answer)
    assert output.citations, "debe citar el chunk del tiramisú"
    assert all(c.chunk_id in {"c_c1"} for c in output.citations)
    assert not output.insufficient_context


def test_stream_yields_pieces() -> None:
    llm = _llm()
    messages = [
        Message(role="system", content="Responde en una frase que el restaurante está en pruebas."),
        Message(role="user", content="[idioma=es] ¿Tenéis terraza?"),
    ]

    async def collect() -> str:
        text = ""
        async for piece in llm.stream(messages):
            text += piece
        return text

    text = asyncio.run(collect())
    assert len(text) > 10
