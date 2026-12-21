"""Conexão assíncrona com o Postgres (SQLAlchemy 2 + asyncpg)."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine(database_url: str) -> AsyncEngine:
    # pool_pre_ping testa a conexão antes de usar: evita erro depois de o banco reiniciar.
    return create_async_engine(database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: depois do commit, os objetos continuam legíveis. Com True, ler
    # um atributo recarregaria do banco fora de um await e daria MissingGreenlet.
    return async_sessionmaker(engine, expire_on_commit=False)
