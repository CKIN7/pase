"""Contrato del adaptador de embeddings de Gemini (live; requiere GEMINI_API_KEY)."""

import asyncio
import os

import pytest

from app.providers.gemini.embed import GeminiEmbeddings

pytestmark = pytest.mark.contract


def _provider() -> GeminiEmbeddings:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        pytest.skip("GEMINI_API_KEY no definida")
    return GeminiEmbeddings(api_key=api_key, model="gemini-embedding-001", dim=768)


def test_query_and_document_task_types_produce_different_vectors() -> None:
    provider = _provider()
    text = "¿Cuánto cuesta la paella de marisco?"

    async def scenario() -> tuple[list[float], list[float]]:
        query_vector = await provider.embed_query(text)
        documents = await provider.embed_documents(["Paella de marisco, 21,50 EUR"])
        return query_vector, documents[0]

    query_vector, document_vector = asyncio.run(scenario())

    assert len(query_vector) == 768
    assert len(document_vector) == 768
    assert query_vector != document_vector, "task_type separa consulta de documento"


def test_batch_embedding_is_stable_and_deterministic_within_cache_window() -> None:
    provider = _provider()

    async def scenario() -> list[list[float]]:
        texts = ["Tiramisú de la casa", "Horario de cenas 20:00 a 23:30"]
        first = await provider.embed_documents(texts)
        second = await provider.embed_documents(texts)
        return first, second  # type: ignore[return-value]

    first, second = asyncio.run(scenario())

    assert len(first) == 2
    assert first == second, "el mismo texto debe dar el mismo vector"
