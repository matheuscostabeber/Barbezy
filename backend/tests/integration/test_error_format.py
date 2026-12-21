"""Todo erro da API sai como {"code", "message"}: o code para o frontend, a message para a tela."""

from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.tenancy import CurrentMember, current_member
from app.main import create_app

SHOP = "aaaaaaaa-0000-0000-0000-000000000001"


def client() -> TestClient:
    app = create_app(Settings(sentry_dsn=None))

    @app.get("/api/barbershops/{barbershop_id}/probe")
    async def probe(member: Annotated[CurrentMember, Depends(current_member)]) -> None:
        return None

    @app.post("/api/probe/conflict")
    async def conflict() -> None:
        raise ApiError(409, "INVALID_TRANSITION", "Esse agendamento já foi concluído")

    @app.get("/api/probe/limit")
    async def limit(page_size: int) -> None:
        return None

    return TestClient(app)


def test_unauthenticated_request_returns_code_and_message() -> None:
    response = client().get(f"/api/barbershops/{SHOP}/probe")

    assert response.status_code == 401
    assert response.json() == {"code": "UNAUTHENTICATED", "message": "Não autenticado"}


def test_unknown_route_returns_not_found_code() -> None:
    response = client().get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"code": "NOT_FOUND", "message": "Não encontrado"}


def test_business_error_keeps_its_own_code_and_message() -> None:
    response = client().post("/api/probe/conflict")

    assert response.status_code == 409
    assert response.json() == {
        "code": "INVALID_TRANSITION",
        "message": "Esse agendamento já foi concluído",
    }


def test_invalid_input_lists_the_fields() -> None:
    response = client().get("/api/probe/limit?page_size=abc")

    assert response.status_code == 422
    assert response.json() == {
        "code": "VALIDATION_ERROR",
        "message": "Dados inválidos",
        "errors": [{"field": "query.page_size", "type": "int_parsing"}],
    }


def test_method_not_allowed_uses_the_same_format() -> None:
    response = client().delete("/api/health")

    assert response.status_code == 405
    assert response.json() == {"code": "METHOD_NOT_ALLOWED", "message": "Método não permitido"}
