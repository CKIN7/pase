"""El orquestador como contrato del producto: eventos, no-he-conseguido y citas."""

import pytest

from app.config import Settings
from app.core.citations.validator import NO_CONSTA
from app.core.contracts import InboundMessage
from app.core.orchestrator import Orchestrator
from app.core.prompts.loader import load_prompt
from app.core.rag.answer_schema import AnswerOutput, Citation
from app.core.rag.domain import Chunk, RetrievedChunk
from app.core.rag.retrieval import RetrievalEngine
from app.providers.echo import EchoLLM


class FakeEmbeddings:
    name = "fake"
    model = "fake-embed"
    dim = 4

    async def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0, 0.0]] * len(texts)

    async def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


class FakeVectorStore:
    name = "fake"

    def __init__(self, results: list[RetrievedChunk]) -> None:
        self._results = results

    async def search(self, tenant_id, query_vector, *, limit):
        return self._results[:limit]


class FakeChunkRepo:
    def __init__(self, chunks: list[Chunk]) -> None:
        self._chunks = chunks

    def list_for_tenant(self, tenant_id: str) -> list[Chunk]:
        return self._chunks


class FakeLLMStructured:
    name = "fake-structured"
    model = "fake"

    def __init__(self, output: AnswerOutput) -> None:
        self._output = output
        self.calls: list[dict] = []

    def stream(self, messages, **kwargs):
        async def gen():
            yield ""

        return gen()

    async def structured(self, *, system, user, schema_model, temperature=0.0):
        self.calls.append({"system": system, "user": user})
        return self._output


TERRAZA_CHUNK = Chunk(
    chunk_id="c_terraza",
    document_path="es/ubicacion.md",
    tenant_id="demo",
    ordinal=0,
    text="La terraza funciona de abril a octubre y tiene seis mesas.",
    breadcrumb="Ubicación > Terraza",
    seccion="ubicacion",
    idioma="es",
    metadata={},
)

RETRIEVED = RetrievedChunk(
    chunk_id=TERRAZA_CHUNK.chunk_id,
    document_id=TERRAZA_CHUNK.document_path,
    tenant_id="demo",
    text=TERRAZA_CHUNK.text,
    section=TERRAZA_CHUNK.breadcrumb,
    score=0.77,
    rank_dense=1,
)


def _orchestrator(
    output: AnswerOutput, *, strong: bool = True
) -> tuple[Orchestrator, FakeLLMStructured]:
    settings = Settings(
        _env_file=None,
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
        log_level="WARNING",
    )
    llm = FakeLLMStructured(output)
    engine = RetrievalEngine(
        embeddings=FakeEmbeddings(),
        vector_store=FakeVectorStore([RETRIEVED] if strong else []),
        chunk_repository=FakeChunkRepo([TERRAZA_CHUNK]),
    )
    return Orchestrator(settings=settings, llm=llm, retrieval=engine), llm


def _inbound() -> InboundMessage:
    return InboundMessage(tenant_id="demo", text="¿Tenéis terraza?", locale="es")


async def _collect(events):
    return [event async for event in events]


@pytest.mark.asyncio
async def test_full_pipeline_emits_tokens_citations_and_done() -> None:
    output = AnswerOutput(
        answer="La terraza funciona de abril a octubre y tiene seis mesas.",
        citations=[Citation(claim="terraza abril-octubre", chunk_id="c_terraza")],
    )
    orch, llm = _orchestrator(output)

    events = await _collect(orch.stream_reply(_inbound()))

    kinds = [e.type for e in events]
    assert kinds[-1] == "done"
    assert "token" in kinds
    assert "citation" in kinds

    answer_text = "".join(e.text for e in events if e.type == "token")
    assert "abril a octubre" in answer_text

    citation = next(e for e in events if e.type == "citation")
    assert citation.chunk_id == "c_terraza"
    assert citation.source == "ubicacion.md"
    assert citation.section == "Ubicación > Terraza"
    assert citation.snippet  # el cliente puede ver de dónde salió

    # El LLM recibió el prompt versionado y el contexto delimitado
    assert llm.calls[0]["system"] == load_prompt("answer", "v1.md")
    assert "[c_terraza |" in llm.calls[0]["user"]


@pytest.mark.asyncio
async def test_below_threshold_says_no_consta_without_calling_llm() -> None:
    output = AnswerOutput(answer="debería no llegar", citations=[])
    orch, llm = _orchestrator(output, strong=False)

    events = await _collect(orch.stream_reply(_inbound()))

    tokens = "".join(e.text for e in events if e.type == "token")
    assert "No lo tengo" in tokens
    assert llm.calls == [], "bajo umbral no debe gastar una llamada al LLM"
    assert [e.type for e in events][-1] == "done"
    assert all(e.type != "citation" for e in events)


@pytest.mark.asyncio
async def test_invented_citation_never_reaches_the_client() -> None:
    output = AnswerOutput(
        answer="La terraza funciona de abril a octubre.",
        citations=[
            Citation(claim="terraza", chunk_id="c_terraza"),
            Citation(claim="tenemos yate", chunk_id="c_inventado"),
        ],
    )
    orch, _ = _orchestrator(output)

    events = await _collect(orch.stream_reply(_inbound()))

    cited_ids = [e.chunk_id for e in events if e.type == "citation"]
    assert cited_ids == ["c_terraza"], "la cita inventada se elimina en el borde"


@pytest.mark.asyncio
async def test_no_retrieval_configured_is_honest() -> None:
    settings = Settings(_env_file=None, env="test", answer_provider="echo", answer_model="x")
    orch = Orchestrator(settings=settings, llm=EchoLLM("echo"), retrieval=None)

    events = await _collect(orch.stream_reply(_inbound()))

    tokens = "".join(e.text for e in events if e.type == "token")
    assert "No lo tengo" in tokens
    assert events[-1].type == "done"


def test_no_consta_text_matches_validator_default() -> None:
    # El orquestador y el validador comparten la misma constante: mismo texto al cliente.
    assert NO_CONSTA.startswith("No lo tengo en la información")
    assert "carta" in NO_CONSTA and "reservas" in NO_CONSTA
