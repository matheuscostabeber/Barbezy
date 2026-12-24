"""T8 / AUTH-08, AUTH-09: cada requisição enxerga só a sua barbearia; quem é de fora leva 404."""

from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from support import query

from app.core.config import Settings
from app.core.tenancy import CurrentMember, current_member, current_user_id, tenant_session
from app.main import create_app

pytestmark = pytest.mark.req("AUTH-08")

SHOP_A = "aaaaaaaa-0000-0000-0000-000000000001"
SHOP_B = "bbbbbbbb-0000-0000-0000-000000000002"
MISSING_SHOP = "cccccccc-0000-0000-0000-000000000003"
OWNER_A = "11111111-0000-0000-0000-000000000001"
OWNER_B = "22222222-0000-0000-0000-000000000002"
INACTIVE_BARBER_A = "33333333-0000-0000-0000-000000000003"


@pytest.fixture
def shops(migrated_db: str) -> str:
    query(
        migrated_db,
        "INSERT INTO users (id, name) VALUES "
        f"('{OWNER_A}', 'Dono A'), ('{OWNER_B}', 'Dono B'), ('{INACTIVE_BARBER_A}', 'Ex-barbeiro')",
        "INSERT INTO barbershops (id, slug, name, timezone, accent_color) VALUES "
        f"('{SHOP_A}', 'casa-a', 'Casa A', 'America/Sao_Paulo', '#000000'), "
        f"('{SHOP_B}', 'casa-b', 'Casa B', 'America/Sao_Paulo', '#000000')",
        "INSERT INTO members (barbershop_id, user_id, role, active) VALUES "
        f"('{SHOP_A}', '{OWNER_A}', 'owner', true), "
        f"('{SHOP_A}', '{OWNER_A}', 'barber', true), "
        f"('{SHOP_A}', '{INACTIVE_BARBER_A}', 'barber', false), "
        f"('{SHOP_B}', '{OWNER_B}', 'owner', true)",
    )
    return migrated_db


@pytest.fixture
def client_as(shops: str) -> Iterator[Any]:
    """Cliente HTTP logado como o usuário pedido (o login de verdade chega na T20)."""
    app = create_app(Settings(database_url=shops, sentry_dsn=None))

    # Rota de exemplo, como as rotas de barbearia das próximas fases vão usar.
    @app.get("/api/barbershops/{barbershop_id}/probe")
    async def probe(
        member: Annotated[CurrentMember, Depends(current_member)],
        session: Annotated[AsyncSession, Depends(tenant_session)],
    ) -> dict[str, Any]:
        visible = await session.execute(text("SELECT DISTINCT barbershop_id::text FROM members"))
        db_role = await session.execute(text("SELECT current_user"))
        return {
            "roles": sorted(member.roles),
            "visible_shops": [row[0] for row in visible],
            "db_role": db_role.scalar(),
        }

    with TestClient(app) as client:

        def login(user_id: str) -> TestClient:
            app.dependency_overrides[current_user_id] = lambda: user_id
            return client

        yield login


@pytest.mark.req("AUTH-09")
def test_resource_of_another_barbershop_returns_404(client_as: Any) -> None:
    response = client_as(OWNER_A).get(f"/api/barbershops/{SHOP_B}/probe")

    assert response.status_code == 404


@pytest.mark.req("AUTH-09")
def test_404_does_not_reveal_whether_the_barbershop_exists(client_as: Any) -> None:
    other_shop = client_as(OWNER_A).get(f"/api/barbershops/{SHOP_B}/probe")
    missing_shop = client_as(OWNER_A).get(f"/api/barbershops/{MISSING_SHOP}/probe")

    assert other_shop.status_code == missing_shop.status_code == 404
    assert other_shop.json() == missing_shop.json()


@pytest.mark.req("AUTH-09")
def test_inactive_member_has_no_access(client_as: Any) -> None:
    response = client_as(INACTIVE_BARBER_A).get(f"/api/barbershops/{SHOP_A}/probe")

    assert response.status_code == 404


def test_member_sees_only_their_barbershop_as_app_user(client_as: Any) -> None:
    response = client_as(OWNER_A).get(f"/api/barbershops/{SHOP_A}/probe")

    assert response.status_code == 200
    assert response.json() == {
        "roles": ["barber", "owner"],  # papéis acumuláveis
        "visible_shops": [SHOP_A],  # a consulta não filtra: quem filtra é a RLS
        "db_role": "app_user",  # nunca o dono das tabelas nem um superusuário
    }


def test_invalid_barbershop_id_is_rejected(client_as: Any) -> None:
    response = client_as(OWNER_A).get("/api/barbershops/not-a-uuid/probe")

    assert response.status_code == 422


def test_request_without_login_is_rejected(shops: str) -> None:
    app = create_app(Settings(database_url=shops, sentry_dsn=None))

    @app.get("/api/barbershops/{barbershop_id}/probe")
    async def probe(member: Annotated[CurrentMember, Depends(current_member)]) -> None:
        return None

    with TestClient(app) as client:
        response = client.get(f"/api/barbershops/{SHOP_A}/probe")

    assert response.status_code == 401


def test_commit_failure_is_reported_to_the_client(shops: str) -> None:
    # Restrição só conferida no commit: a escrita passa, o COMMIT falha.
    query(
        shops,
        "CREATE TABLE probe_commit (id int, "
        "CONSTRAINT uq_probe_commit UNIQUE (id) DEFERRABLE INITIALLY DEFERRED)",
        "GRANT INSERT ON probe_commit TO app_user",
    )
    app = create_app(Settings(database_url=shops, sentry_dsn=None))
    app.dependency_overrides[current_user_id] = lambda: OWNER_A

    @app.post("/api/barbershops/{barbershop_id}/probe")
    async def write_twice(
        member: Annotated[CurrentMember, Depends(current_member)],
        session: Annotated[AsyncSession, Depends(tenant_session)],
    ) -> dict[str, str]:
        await session.execute(text("INSERT INTO probe_commit VALUES (1), (1)"))
        return {"status": "ok"}

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(f"/api/barbershops/{SHOP_A}/probe")
    finally:
        query(shops, "DROP TABLE probe_commit")

    # O cliente não pode ouvir "deu certo" de algo que não foi salvo.
    assert response.status_code == 500
