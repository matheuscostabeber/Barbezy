"""Funções de apoio para os testes de integração com banco (migrations e RLS)."""

import asyncio
from pathlib import Path
from typing import Any

from alembic.config import Config
from sqlalchemy import text

from app.core.db import create_engine

BACKEND_DIR = Path(__file__).resolve().parents[2]


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def query(url: str, *statements: str) -> list[Any]:
    """Roda os comandos em ordem, na mesma conexão, e devolve as linhas do último."""

    async def run() -> list[Any]:
        engine = create_engine(url)
        try:
            async with engine.begin() as connection:
                rows: list[Any] = []
                for statement in statements:
                    result = await connection.execute(text(statement))
                    rows = list(result.all()) if result.returns_rows else []
                return rows
        finally:
            await engine.dispose()

    return asyncio.run(run())
