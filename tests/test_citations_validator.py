from app.core.citations.validator import validate_answer
from app.core.rag.answer_schema import AnswerOutput, Citation
from app.core.rag.domain import RetrievedChunk


def _chunk(chunk_id: str, text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id="es/menu.md",
        tenant_id="demo",
        text=text,
        section="Carta > Postres",
        score=0.8,
    )


CONTEXT = [
    _chunk("c_aaa", "El tiramisú lleva gluten, huevo y lácteos."),
    _chunk("c_bbb", "El sorbete de limón es apto vegano."),
]


def test_keeps_citations_that_exist_in_context() -> None:
    output = AnswerOutput(
        answer="El tiramisú lleva gluten, huevo y lácteos.",
        citations=[Citation(claim="tiramisú con gluten", chunk_id="c_aaa")],
    )

    validated = validate_answer(output, CONTEXT)

    assert not validated.insufficient
    assert not validated.unsupported
    assert validated.removed_citations == 0
    assert validated.citations[0].chunk_id == "c_aaa"


def test_removes_invented_citation_and_marks_partial() -> None:
    output = AnswerOutput(
        answer="El tiramisú lleva gluten y además hay parking gratuito.",
        citations=[
            Citation(claim="tiramisú con gluten", chunk_id="c_aaa"),
            Citation(claim="parking gratuito", chunk_id="c_INVENTADO"),
        ],
    )

    validated = validate_answer(output, CONTEXT)

    assert [c.chunk_id for c in validated.citations] == ["c_aaa"]
    assert validated.removed_citations == 1


def test_insufficient_context_replaces_answer_with_no_consta() -> None:
    output = AnswerOutput(
        answer="Tengo un yate en venta.",
        citations=[],
        insufficient_context=True,
    )

    validated = validate_answer(output, CONTEXT)

    assert validated.insufficient
    assert "No lo tengo" in validated.answer
    assert validated.citations == []
    assert not validated.unsupported


def test_factual_answer_without_citations_is_unsupported() -> None:
    output = AnswerOutput(
        answer="El tiramisú lleva gluten, huevo y lácteos.",
        citations=[],
    )

    validated = validate_answer(output, CONTEXT)

    assert not validated.insufficient
    assert validated.unsupported, "afirmación factual sin cita debe quedar marcada"


def test_courtesy_answer_without_citations_is_still_unsupported_flag() -> None:
    # Las frases de cortesía también se marcan: la métricaunsupported_claims las
    # separa por categoría en evaluación, el validador no adivina intención.
    output = AnswerOutput(answer="¡Buenas tardes!", citations=[])

    validated = validate_answer(output, CONTEXT)

    assert validated.unsupported


def test_empty_answer_is_insufficient() -> None:
    output = AnswerOutput(answer="   ", citations=[])

    validated = validate_answer(output, CONTEXT)

    assert validated.insufficient
