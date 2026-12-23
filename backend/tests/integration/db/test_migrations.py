"""T6 e T18: as migrations aplicam e revertem num banco limpo e criam os roles do design."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from support import alembic_config, query

from app.core.db import create_engine, create_session_factory

TABLES = {"users", "barbershops", "members", "identities", "sessions", "otps"}
APP_ROLES = {"app_owner", "app_user", "app_admin"}


def public_tables(url: str) -> dict[str, str]:
    rows = query(url, "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public'")
    return {name: owner for name, owner in rows if name != "alembic_version"}


def existing_roles(url: str) -> dict[str, tuple[bool, bool]]:
    rows = query(url, "SELECT rolname, rolcanlogin, rolbypassrls FROM pg_roles")
    return {name: (login, bypass) for name, login, bypass in rows if name in APP_ROLES}


def test_migration_applies_and_reverts_on_clean_database(postgres_url: str) -> None:
    config = alembic_config(postgres_url)
    assert public_tables(postgres_url) == {}

    command.upgrade(config, "head")
    # Tabelas com dono app_owner: a API, que conecta como app_user, não é dona e não
    # escapa da RLS (T7).
    assert public_tables(postgres_url) == dict.fromkeys(TABLES, "app_owner")
    assert set(existing_roles(postgres_url)) == APP_ROLES

    command.downgrade(config, "base")
    assert public_tables(postgres_url) == {}
    assert existing_roles(postgres_url) == {}

    # Reverter não deixa sobra que impeça aplicar de novo.
    command.upgrade(config, "head")
    assert set(public_tables(postgres_url)) == TABLES
    command.downgrade(config, "base")


def test_roles_follow_the_design(migrated_db: str) -> None:
    # Pares (pode logar, ignora RLS). Nenhum loga direto: cada ambiente cria seu usuário de login
    # e dá a ele um destes papéis. Só o app_admin ignora a RLS (crons e admin).
    assert existing_roles(migrated_db) == {
        "app_owner": (False, False),
        "app_user": (False, False),
        "app_admin": (False, True),
    }


def test_app_user_reads_and_writes_data_but_cannot_change_schema(migrated_db: str) -> None:
    [(email,)] = query(
        migrated_db,
        "SET ROLE app_user",
        "INSERT INTO users (name, email) VALUES ('Ana', 'ana@example.com') RETURNING email",
    )
    assert email == "ana@example.com"

    with pytest.raises(ProgrammingError, match="permission denied"):
        query(migrated_db, "SET ROLE app_user", "CREATE TABLE intruder (id int)")
    with pytest.raises(ProgrammingError, match="must be owner"):
        query(migrated_db, "SET ROLE app_user", "DROP TABLE users")


def test_email_is_unique_ignoring_case(migrated_db: str) -> None:
    query(migrated_db, "INSERT INTO users (name, email) VALUES ('Ana', 'ana@example.com')")

    with pytest.raises(Exception, match="duplicate key"):
        query(migrated_db, "INSERT INTO users (name, email) VALUES ('Outra', 'ANA@example.com')")


def test_member_role_accepts_only_owner_or_barber(migrated_db: str) -> None:
    insert_member = (
        "WITH u AS (INSERT INTO users (name) VALUES ('Bia') RETURNING id), "
        "b AS (INSERT INTO barbershops (slug, name, timezone, accent_color) "
        "VALUES ('{slug}', 'Barbearia', 'America/Sao_Paulo', '#000000') RETURNING id) "
        "INSERT INTO members (barbershop_id, user_id, role) "
        "SELECT b.id, u.id, '{role}' FROM u, b RETURNING role"
    )
    assert query(migrated_db, insert_member.format(slug="casa-a", role="owner")) == [("owner",)]
    assert query(migrated_db, insert_member.format(slug="casa-b", role="barber")) == [("barber",)]

    with pytest.raises(Exception, match="check constraint"):
        query(migrated_db, insert_member.format(slug="casa-c", role="admin"))


def test_session_factory_runs_queries_on_the_database(migrated_db: str) -> None:
    async def run() -> str:
        engine = create_engine(migrated_db)
        try:
            async with create_session_factory(engine)() as session:
                return str((await session.execute(text("SELECT current_database()"))).scalar())
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == "test"
