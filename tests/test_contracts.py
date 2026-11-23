import pytest
from pydantic import TypeAdapter, ValidationError

from app.core.contracts import (
    ActionPart,
    CitationPart,
    HandoffPart,
    InboundMessage,
    OutboundMessage,
    Part,
    TextPart,
)


def test_inbound_defaults_are_safe() -> None:
    message = InboundMessage(tenant_id="t1", text="hola")

    assert message.channel == "web"
    assert message.locale == "es"
    assert message.session_id
    assert message.user_ref is None


def test_inbound_rejects_empty_text() -> None:
    with pytest.raises(ValidationError):
        InboundMessage(tenant_id="t1", text="")


def test_inbound_rejects_unknown_channel() -> None:
    with pytest.raises(ValidationError):
        InboundMessage(tenant_id="t1", text="hola", channel="telegram")  # type: ignore[arg-type]


def test_outbound_parts_roundtrip_with_discriminator() -> None:
    adapter = TypeAdapter(Part)
    original = [
        TextPart(text="Sí, hay terraza."),
        CitationPart(chunk_id="c_0031", source="ubicacion.md", section="Ubicación > Terraza"),
        ActionPart(label="Reservar", url="https://calendly.com/x/y"),
        HandoffPart(reason="grupo de 12 personas"),
    ]

    payload = [part.model_dump() for part in original]
    restored = [adapter.validate_python(item) for item in payload]

    assert restored == original


def test_outbound_message_is_json_serializable() -> None:
    message = OutboundMessage(
        session_id="s1",
        trace_id="t1",
        parts=[TextPart(text="hola"), CitationPart(chunk_id="c1", source="faq.md")],
    )

    restored = OutboundMessage.model_validate_json(message.model_dump_json())

    assert restored.parts == message.parts
    assert restored.locale == "es"


def test_unknown_part_type_is_rejected() -> None:
    adapter = TypeAdapter(Part)

    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "video", "url": "x"})
