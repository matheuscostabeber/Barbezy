"""T19 / AUTH-02: mais de 5 tentativas de login/OTP em 15 min, por identificador ou por IP → 429."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.rate_limit import RateLimiter, RateLimiterDep, limit_by_ip
from app.main import create_app

pytestmark = pytest.mark.req("AUTH-02")

MINUTE = 60.0
START = 1_800_000_000.0  # um instante fixo qualquer


class FakeClock:
    """Relógio dos testes: o tempo só anda quando o teste manda."""

    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> float:
        return self.now


class LoginAttempt(BaseModel):
    email: str


def with_client_ip(app: FastAPI) -> Any:
    """Faz a requisição vir do IP do cabeçalho `x-test-ip`, para simular vários clientes."""

    async def wrapped(scope: Any, receive: Any, send: Any) -> None:
        ip = dict(scope.get("headers", [])).get(b"x-test-ip")
        if ip:
            scope = {**scope, "client": (ip.decode(), 50000)}
        await app(scope, receive, send)

    return wrapped


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(redis_url: str, clock: FakeClock) -> Iterator[TestClient]:
    app = create_app(Settings(redis_url=redis_url, sentry_dsn=None))

    # Rota de exemplo, como as de login e OTP (T20, T22) vão usar o limite.
    @app.post("/api/probe-login", dependencies=[Depends(limit_by_ip)])
    async def probe_login(body: LoginAttempt, limiter: RateLimiterDep) -> dict[str, str]:
        await limiter.hit("identifier", body.email)
        return {"status": "ok"}

    with TestClient(with_client_ip(app)) as test_client:
        app.state.rate_limiter = RateLimiter(app.state.redis, clock=clock)
        yield test_client


def attempt(client: TestClient, email: str = "ana@example.com", ip: str = "10.0.0.1") -> Any:
    return client.post("/api/probe-login", json={"email": email}, headers={"x-test-ip": ip})


def test_sixth_attempt_within_15_minutes_returns_429(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        assert attempt(client).status_code == 200
        clock.now += 2 * MINUTE

    response = attempt(client)

    assert response.status_code == 429
    assert response.json() == {
        "code": "TOO_MANY_ATTEMPTS",
        "message": "Muitas tentativas, aguarde 5 min",
    }
    # 1ª tentativa em START; agora é START + 10 min: faltam 5 min para ela sair da janela.
    assert response.headers["Retry-After"] == "300"


def test_accepts_again_when_the_window_ends(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        attempt(client)
    assert attempt(client).status_code == 429

    clock.now = START + 15 * MINUTE

    assert attempt(client).status_code == 200


def test_refused_attempts_do_not_extend_the_block(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        attempt(client)

    # O atacante insiste a cada minuto: continua bloqueado, mas só até o fim da janela.
    for minute in range(1, 15):
        clock.now = START + minute * MINUTE
        assert attempt(client).status_code == 429

    clock.now = START + 15 * MINUTE
    assert attempt(client).status_code == 200


def test_window_slides_one_attempt_at_a_time(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        attempt(client)
        clock.now += MINUTE

    # START + 15 min: só a 1ª tentativa saiu da janela, então só uma nova passa.
    clock.now = START + 15 * MINUTE
    assert attempt(client).status_code == 200
    assert attempt(client).status_code == 429


def test_identifier_limit_applies_from_any_ip(client: TestClient) -> None:
    for number in range(5):
        attempt(client, email="ana@example.com", ip=f"10.0.0.{number}")

    # Mesmo e-mail com maiúsculas e espaços conta como o mesmo identificador.
    response = attempt(client, email=" Ana@Example.com ", ip="10.0.0.99")

    assert response.status_code == 429
    assert attempt(client, email="bia@example.com", ip="10.0.0.99").status_code == 200


def test_ip_limit_applies_to_any_identifier(client: TestClient) -> None:
    for number in range(5):
        attempt(client, email=f"user{number}@example.com", ip="10.0.0.1")

    assert attempt(client, email="new@example.com", ip="10.0.0.1").status_code == 429
    assert attempt(client, email="new@example.com", ip="10.0.0.2").status_code == 200


def test_concurrent_attempts_never_exceed_the_limit(redis_url: str) -> None:
    async def run() -> list[bool]:
        redis = Redis.from_url(redis_url)
        limiter = RateLimiter(redis)

        async def accepted() -> bool:
            try:
                await limiter.hit("identifier", "ana@example.com")
            except ApiError:
                return False
            return True

        try:
            return await asyncio.gather(*(accepted() for _ in range(20)))
        finally:
            await redis.aclose()

    assert sum(asyncio.run(run())) == 5


def test_redis_keeps_no_email_or_ip(client: TestClient, redis_url: str) -> None:
    attempt(client, email="ana@example.com", ip="10.0.0.1")

    async def keys() -> list[bytes]:
        redis = Redis.from_url(redis_url)
        try:
            return [key async for key in redis.scan_iter()]
        finally:
            await redis.aclose()

    stored = b" ".join(asyncio.run(keys()))
    assert stored.count(b"rate_limit:") == 2
    assert b"ana@example.com" not in stored
    assert b"10.0.0.1" not in stored
