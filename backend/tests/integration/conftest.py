"""Postgres descartável para os testes de integração (precisa do Docker aberto)."""

from collections.abc import Iterator

import pytest
from testcontainers.community.postgres import PostgresContainer

# Mesma imagem do docker compose local e de produção.
POSTGRES_IMAGE = "postgres:16-alpine"


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as postgres:
        yield postgres.get_connection_url()
