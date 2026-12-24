"""Cria o app FastAPI: rotas, banco, Redis, Sentry e os handlers de erro."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.email import SmtpEmailSender
from app.core.errors import register_error_handlers
from app.core.logging import configurar_logging
from app.core.rate_limit import RateLimiter
from app.modules.auth import otp, sessions


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configurar_logging()
    if settings.sentry_dsn:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.ambiente,
            traces_sample_rate=settings.sentry_traces_sample_rate,
            # LGPD: não manda IP/usuário, cookies (a sessão mora neles), corpo das requisições,
            # valores das variáveis no erro nem parâmetros de SQL: todos podem ter nome,
            # e-mail ou telefone do cliente. O stack trace e a mensagem continuam indo.
            data_collection={
                "user_info": False,
                "cookies": {"mode": "off"},
                "http_bodies": [],
                "stack_frame_variables": False,
                "database_query_data": False,
            },
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Uma engine (com seu pool de conexões) por processo: criada quando a API sobe e
        # fechada quando ela para.
        engine = create_engine(settings.database_url)
        app.state.session_factory = create_session_factory(engine)
        # Os timeouts fazem um Redis fora do ar virar erro em 2 s, em vez de travar o login.
        app.state.redis = Redis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        )
        app.state.rate_limiter = RateLimiter(app.state.redis)
        yield
        await app.state.redis.aclose()
        await engine.dispose()

    app = FastAPI(
        title="Barbezy API",
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.state.settings = settings
    app.state.email_sender = SmtpEmailSender(
        settings.smtp_host, settings.smtp_port, settings.email_from
    )
    app.include_router(otp.router)
    app.include_router(sessions.auth_router)
    app.include_router(sessions.me_router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
