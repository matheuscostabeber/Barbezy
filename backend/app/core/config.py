"""Configuração lida das variáveis de ambiente (e do arquivo .env, se existir)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ambiente: str = "local"
    # Vazio = Sentry desligado (o normal na máquina local).
    sentry_dsn: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
