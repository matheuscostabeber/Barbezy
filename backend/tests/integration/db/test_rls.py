"""T7 / AUTH-08: a RLS do Postgres isola as barbearias, mesmo sem filtro na query."""

import pytest
from sqlalchemy.exc import DBAPIError
from support import query

pytestmark = pytest.mark.req("AUTH-08")

SHOP_A = "aaaaaaaa-0000-0000-0000-000000000001"
SHOP_B = "bbbbbbbb-0000-0000-0000-000000000002"

# Tabela com barbershop_id e sem RLS forçada + policy é um vazamento esperando acontecer.
TABLES_WITHOUT_TENANT_ISOLATION = """
SELECT t.relname
FROM pg_class t
JOIN pg_namespace n ON n.oid = t.relnamespace
JOIN pg_attribute a ON a.attrelid = t.oid AND a.attname = 'barbershop_id' AND NOT a.attisdropped
WHERE n.nspname = 'public'
  AND t.relkind IN ('r', 'p')
  AND NOT (
      t.relrowsecurity
      AND t.relforcerowsecurity
      AND EXISTS (
          SELECT 1 FROM pg_policies p
          WHERE p.schemaname = 'public' AND p.tablename = t.relname
      )
  )
ORDER BY t.relname
"""


def as_app_user(url: str, shop_id: str | None, *statements: str) -> list[object]:
    """Roda como a API (app_user), com a barbearia do contexto definida só nesta transação."""
    context = [f"SELECT set_config('app.barbershop_id', '{shop_id}', true)"] if shop_id else []
    return query(url, "SET ROLE app_user", *context, *statements)


@pytest.fixture
def two_shops(migrated_db: str) -> str:
    """Barbearias A e B, cada uma com um membro (criadas como superusuário, sem RLS)."""
    query(
        migrated_db,
        "INSERT INTO users (id, name) VALUES "
        "('11111111-0000-0000-0000-000000000001', 'Dono A'), "
        "('22222222-0000-0000-0000-000000000002', 'Dono B')",
        "INSERT INTO barbershops (id, slug, name, timezone, accent_color) VALUES "
        f"('{SHOP_A}', 'casa-a', 'Casa A', 'America/Sao_Paulo', '#000000'), "
        f"('{SHOP_B}', 'casa-b', 'Casa B', 'America/Sao_Paulo', '#000000')",
        "INSERT INTO members (barbershop_id, user_id, role) VALUES "
        f"('{SHOP_A}', '11111111-0000-0000-0000-000000000001', 'owner'), "
        f"('{SHOP_B}', '22222222-0000-0000-0000-000000000002', 'owner')",
    )
    return migrated_db


def members_by_shop(url: str) -> dict[str, bool]:
    rows = query(url, "SELECT barbershop_id::text, active FROM members")
    return {shop: active for shop, active in rows}


def test_rls_isolates_tenants(two_shops: str) -> None:
    # Sem WHERE: quem filtra é o banco.
    rows = as_app_user(two_shops, SHOP_A, "SELECT barbershop_id::text FROM members")
    assert rows == [(SHOP_A,)]


def test_rls_blocks_writes_to_another_tenant(two_shops: str) -> None:
    # UPDATE sem WHERE só alcança as linhas da barbearia do contexto.
    as_app_user(two_shops, SHOP_A, "UPDATE members SET active = false")
    assert members_by_shop(two_shops) == {SHOP_A: False, SHOP_B: True}

    as_app_user(two_shops, SHOP_A, "DELETE FROM members")
    assert members_by_shop(two_shops) == {SHOP_B: True}

    with pytest.raises(DBAPIError, match="row-level security"):
        as_app_user(
            two_shops,
            SHOP_A,
            "INSERT INTO members (barbershop_id, user_id, role) "
            f"VALUES ('{SHOP_B}', '11111111-0000-0000-0000-000000000001', 'barber')",
        )


def test_rls_without_tenant_context_sees_nothing(two_shops: str) -> None:
    # Esqueceu de definir a barbearia? A API não vê nada, em vez de ver tudo.
    assert as_app_user(two_shops, None, "SELECT * FROM members") == []


def test_every_tenant_table_has_forced_rls_and_policy(migrated_db: str) -> None:
    assert query(migrated_db, TABLES_WITHOUT_TENANT_ISOLATION) == []


def test_guardian_catches_a_table_without_policy(migrated_db: str) -> None:
    query(migrated_db, "CREATE TABLE probe_without_policy (barbershop_id uuid)")
    try:
        assert query(migrated_db, TABLES_WITHOUT_TENANT_ISOLATION) == [("probe_without_policy",)]
    finally:
        query(migrated_db, "DROP TABLE probe_without_policy")


def test_rls_with_empty_tenant_context_sees_nothing(two_shops: str) -> None:
    # Numa conexão reaproveitada, depois da transação a variável fica '' (texto vazio).
    rows = query(
        two_shops,
        "SET ROLE app_user",
        "SELECT set_config('app.barbershop_id', '', false)",
        "SELECT * FROM members",
    )
    assert rows == []
