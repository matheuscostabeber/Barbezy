"""Postgres descartável para os testes de integração (precisa do Docker aberto)."""

from collections.abc import Iterator

import pytest
from alembic import command
from support import alembic_config
from testcontainers.community.postgres import PostgresContainer

# Mesma imagem do docker compose local e de produção.
POSTGRES_IMAGE = "postgres:16-alpine"


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def migrated_db(postgres_url: str) -> Iterator[str]:
    """Banco com todas as migrations aplicadas, revertidas ao fim do teste."""
    config = alembic_config(postgres_url)
    command.upgrade(config, "head")
    yield postgres_url
    command.downgrade(config, "base")
