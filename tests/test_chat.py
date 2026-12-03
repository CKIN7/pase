import json
from typing import Any

from fastapi.testclient import TestClient

from app.bootstrap import build_deps, create_app
from app.config import Settings


def parse_sse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    current: str | None = None
    for line in raw.splitlines():
        if line.startswith("event:"):
            current = line.removeprefix("event:").strip()
        elif line.startswith("data:"):
            payload = json.loads(line.removeprefix("data:").strip())
            events.append((current or payload.get("type", ""), payload))
            current = None
    return events


def test_chat_streams_tokens_and_closes_with_done(client: TestClient) -> None:
    response = client.post("/api/chat", json={"text": "¿Tenéis terraza?"})

    assert response.status_code == 200
    events = parse_sse(response.text)

    kinds = [kind for kind, _ in events]
    assert "token" in kinds
    assert kinds[-1] == "done"

    answer = "".join(payload["text"] for kind, payload in events if kind == "token")
    # Fase 2: sin retrieval configurado el chat es honesto ("no consta"), no "en pruebas".
    assert "No lo tengo" in answer

    done = events[-1][1]
    assert done["session_id"]
    assert done["trace_id"]
    assert done["message_id"]


def test_chat_reuses_the_session_id(client: TestClient) -> None:
    response = client.post("/api/chat", json={"text": "hola", "session_id": "s-123"})

    events = parse_sse(response.text)
    done = events[-1][1]

    assert done["session_id"] == "s-123"


def test_chat_rejects_empty_text(client: TestClient) -> None:
    response = client.post("/api/chat", json={"text": "   "})

    assert response.status_code == 422


def test_chat_rejects_unknown_locale(client: TestClient) -> None:
    response = client.post("/api/chat", json={"text": "hola", "locale": "fr"})

    assert response.status_code == 422


def test_tenant_is_never_taken_from_the_client(client: TestClient) -> None:
    response = client.post(
        "/api/chat",
        json={"text": "hola", "tenant_id": "otro-restaurante"},
    )

    assert response.status_code == 200
    assert "otro-restaurante" not in response.text


def test_header_x_tenant_resuelto_si_el_directorio_lo_conoce() -> None:
    """Multi-tenant: X-Tenant válido va al tenant; desconocido cae al default."""

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        env="test",
        answer_provider="echo",
        log_level="WARNING",
        tenants_json='[{"tenant_id":"cazuela","display_name":"La Cazuela"}]',
    )
    deps = build_deps(settings)
    assert deps.tenant_directory is not None
    assert deps.tenant_directory.get("cazuela") is not None
    # La factory del default existe:
    assert deps.booking_factory is not None
    assert deps.booking_factory(settings.default_tenant) is not None
    assert deps.booking_factory("cazuela") is not None

    app = create_app(settings=settings, deps=deps)
    with TestClient(app) as c:
        ok = c.post("/api/chat", json={"text": "hola"}, headers={"X-Tenant": "cazuela"})
        assert ok.status_code == 200
        unknown = c.post("/api/chat", json={"text": "hola"}, headers={"X-Tenant": "intruso"})
        assert unknown.status_code == 200
        # Y descartamos el leak del header en cualquier respuesta:
        assert "intruso" not in unknown.text
