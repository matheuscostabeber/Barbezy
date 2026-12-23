"""Postgres e Redis descartáveis para os testes de integração (precisa do Docker aberto)."""

from collections.abc import Iterator

import pytest
from alembic import command
from support import alembic_config
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

# Mesmas imagens do docker compose local e de produção.
POSTGRES_IMAGE = "postgres:16-alpine"
REDIS_IMAGE = "redis:7-alpine"


@pytest.fixture(scope="session")
def redis_container() -> Iterator[RedisContainer]:
    with RedisContainer(REDIS_IMAGE) as redis:
        yield redis


@pytest.fixture
def redis_url(redis_container: RedisContainer) -> str:
    """Redis vazio a cada teste."""
    with redis_container.get_client() as client:
        client.flushdb()
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(redis_container.port)
    return f"redis://{host}:{port}/0"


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
