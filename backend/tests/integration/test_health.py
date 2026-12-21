"""T5: o health check responde 200 (é o que o Docker e o Caddy vão consultar)."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_responde_200() -> None:
    client = TestClient(create_app(Settings(sentry_dsn=None)))

    resposta = client.get("/api/health")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}
