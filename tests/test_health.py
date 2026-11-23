from fastapi.testclient import TestClient


def test_liveness_is_public_and_cheap(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_readiness_reports_checks_without_qdrant_in_dev(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["llm"] == "ok"
    assert body["checks"]["qdrant"] == "skipped"
