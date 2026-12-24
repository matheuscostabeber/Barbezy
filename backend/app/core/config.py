"""Configuração lida das variáveis de ambiente (e do arquivo .env, se existir)."""

from functools import lru_cache
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Só serve na máquina local e nos testes; fora deles o validador abaixo recusa este valor.
LOCAL_SECRET_KEY = "local-only-secret-key"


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
    # Padrão = Mailpit do docker compose local. Provisório até a T39 trocar pelo Resend.
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "Barbezy <nao-responda@barbezy.local>"
    # Chave secreta do servidor: entra no hash dos códigos OTP. Fora da máquina local,
    # é obrigatório definir SECRET_KEY com um valor próprio, longo e aleatório.
    secret_key: str = LOCAL_SECRET_KEY

    @model_validator(mode="after")
    def require_secret_key_outside_local(self) -> Self:
        if self.ambiente != "local" and self.secret_key == LOCAL_SECRET_KEY:
            raise ValueError("SECRET_KEY precisa ser definida fora do ambiente local")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
