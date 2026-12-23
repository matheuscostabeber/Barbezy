"""Configuração lida das variáveis de ambiente (e do arquivo .env, se existir)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ambiente: str = "local"
    # Padrão = Postgres do docker compose local (infra/docker-compose.yml, porta 5433).
    # Em produção vem da variável DATABASE_URL, com o usuário de login da API.
    database_url: str = "postgresql+asyncpg://barbezy:barbezy@localhost:5433/barbezy"
    # Padrão = Redis do docker compose local. Guarda o rate limit, o cache e a fila.
    redis_url: str = "redis://localhost:6379/0"
    # Vazio = Sentry desligado (o normal na máquina local).
    sentry_dsn: str | None = None
    # Fração das requisições cujo tempo vai para o Sentry (0.1 = 10%). Medir tudo custaria
    # caro na cota grátis do Sentry e não muda o retrato das rotas lentas.
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0, le=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
