"""Contrato de canal: lo único que cruza entre adaptadores y núcleo.

Un canal nuevo se implementa traduciendo a estos tipos. El núcleo no sabe de HTTP,
de iframes ni de WhatsApp.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

Channel = Literal["web", "embed", "email", "whatsapp"]
Locale = Literal["es", "en"]
Role = Literal["system", "user", "assistant"]


class TextPart(BaseModel):
    """Fragmento de respuesta visible."""

    type: Literal["text"] = "text"
    text: str


class CitationPart(BaseModel):
    """Fuente que respalda una afirmación. El `chunk_id` debe existir en el contexto."""

    type: Literal["citation"] = "citation"
    chunk_id: str
    source: str
    section: str | None = None
    snippet: str | None = None


class ActionPart(BaseModel):
    """Acción que el adaptador puede pintar como botón o enlace."""

    type: Literal["action"] = "action"
    kind: Literal["booking_link", "contact"] = "booking_link"
    label: str
    url: str | None = None


class HandoffPart(BaseModel):
    """Derivación a una persona. Nunca se sustituye por una respuesta inventada."""

    type: Literal["handoff"] = "handoff"
    reason: str
    contact_label: str | None = None
    contact_url: str | None = None


Part = Annotated[
    TextPart | CitationPart | ActionPart | HandoffPart,
    Field(discriminator="type"),
]


class InboundMessage(BaseModel):
    """Entrada normalizada. `tenant_id` lo resuelve el servidor, nunca el cliente."""

    tenant_id: str
    session_id: str = Field(default_factory=lambda: uuid4().hex)
    channel: Channel = "web"
    text: str = Field(min_length=1, max_length=4000)
    locale: Locale = "es"
    user_ref: str | None = None


class OutboundMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: uuid4().hex)
    session_id: str
    trace_id: str
    parts: list[Part] = Field(default_factory=list)
    locale: Locale = "es"


# --- Eventos de streaming (transporte: SSE en web/embed) ---


class TokenEvent(BaseModel):
    type: Literal["token"] = "token"
    text: str


class CitationEvent(CitationPart):
    type: Literal["citation"] = "citation"


class ActionEvent(ActionPart):
    type: Literal["action"] = "action"


class HandoffEvent(HandoffPart):
    type: Literal["handoff"] = "handoff"


class DoneEvent(BaseModel):
    type: Literal["done"] = "done"
    message_id: str
    trace_id: str
    session_id: str


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str
    trace_id: str


Event = Annotated[
    TokenEvent | CitationEvent | ActionEvent | HandoffEvent | DoneEvent | ErrorEvent,
    Field(discriminator="type"),
]
