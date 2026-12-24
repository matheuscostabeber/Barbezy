"""Limite de tentativas de login e OTP contra força bruta (AUTH-02).

Janela deslizante no Redis: cada tentativa entra num sorted set com o seu horário como score.
Valem só as tentativas dos últimos 15 minutos; a 6ª dentro desse intervalo leva 429 com
`Retry-After`, até a tentativa mais antiga sair da janela.

Uso numa rota de login:
    @router.post("/login", dependencies=[Depends(limit_by_ip)])
    async def login(body: LoginIn, limiter: RateLimiterDep) -> ...:
        await limiter.hit("identifier", body.email)
"""

import hashlib
import math
import time
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.errors import ApiError

LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 15 * 60

# Roda inteiro dentro do Redis, sem nenhum outro comando no meio: duas tentativas simultâneas
# nunca leem a mesma contagem e passam as duas (o que deixaria passar a 6ª).
# Tentativa recusada não entra no set: o bloqueio termina quando a mais antiga das 5 aceitas
# completa 15 min, mesmo que o atacante continue tentando.
# KEYS[1] = chave; ARGV = agora (ms), janela (ms), limite, id único da tentativa.
# Devolve 0 se aceitou, ou quantos ms faltam para a próxima tentativa ser aceita.
_SLIDING_WINDOW = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[3]) then
    redis.call('ZADD', KEYS[1], now, ARGV[4])
    redis.call('PEXPIRE', KEYS[1], window)
    return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
return tonumber(oldest[2]) + window - now
"""


class RateLimiter:
    def __init__(
        self,
        redis: Redis,
        *,
        max_attempts: int = LOGIN_MAX_ATTEMPTS,
        window_seconds: int = LOGIN_WINDOW_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._script = redis.register_script(_SLIDING_WINDOW)
        self._max_attempts = max_attempts
        self._window_ms = window_seconds * 1000
        self._clock = clock  # os testes trocam o relógio para "pular" os 15 minutos

    async def hit(self, scope: str, value: str) -> None:
        """Registra uma tentativa de `value` (um e-mail, um IP...); acima do limite, 429."""
        now_ms = int(self._clock() * 1000)
        # O e-mail e o IP são dados pessoais (LGPD): no Redis fica só o hash deles. Minúsculas
        # e sem espaços, para "Ana@x.com " e "ana@x.com" somarem no mesmo contador.
        digest = hashlib.sha256(value.strip().lower().encode()).hexdigest()
        retry_after_ms = int(
            await self._script(
                keys=[f"rate_limit:{scope}:{digest}"],
                args=[now_ms, self._window_ms, self._max_attempts, uuid.uuid4().hex],
            )
        )
        if retry_after_ms > 0:
            raise too_many_attempts(retry_after_ms)


def too_many_attempts(retry_after_ms: int) -> ApiError:
    retry_after = max(1, math.ceil(retry_after_ms / 1000))
    minutes = math.ceil(retry_after / 60)
    return ApiError(
        429,
        "TOO_MANY_ATTEMPTS",
        f"Muitas tentativas, aguarde {minutes} min",
        headers={"Retry-After": str(retry_after)},
    )


def get_rate_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]


def client_ip(request: Request) -> str:
    """IP de origem da requisição.

    Atrás do Caddy, `request.client.host` só é o IP do cliente se o uvicorn rodar com
    `--proxy-headers` e `--forwarded-allow-ips` (Fase 10). Ler o X-Forwarded-For aqui à mão
    deixaria qualquer um inventar um IP novo a cada tentativa.
    """
    return request.client.host if request.client else "unknown"


async def limit_by_ip(request: Request, limiter: RateLimiterDep) -> None:
    """Dependência das rotas de login e OTP: limita as tentativas por IP de origem."""
    await limiter.hit("ip", client_ip(request))
