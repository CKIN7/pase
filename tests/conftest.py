import pytest
from fastapi.testclient import TestClient

from app.bootstrap import create_app
from app.config import Settings


@pytest.fixture()
def settings() -> Settings:
    """Configuración de test: sin .env, sin red, proveedor de eco."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        env="test",
        answer_provider="echo",
        answer_model="echo-test",
        log_level="WARNING",
    )


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        return test_client
