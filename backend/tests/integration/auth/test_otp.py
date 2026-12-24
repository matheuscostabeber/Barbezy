"""T20 / AUTH-01, AUTH-03: código de 6 dígitos por e-mail, válido por 10 min e uma vez só."""

import re
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from support import query
from testcontainers.core.container import DockerContainer

from app.core.config import Settings
from app.core.email import EmailMessage
from app.main import create_app
from app.modules.auth import otp

ANA = "ana@example.com"
MAILPIT_IMAGE = "axllent/mailpit:v1.35.1"  # mesma do docker compose local


class FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


def code_in(text: str) -> str:
    match = re.search(r"\b(\d{6})\b", text)
    assert match, text
    return match.group(1)


@pytest.fixture
def settings(migrated_db: str, redis_url: str) -> Settings:
    return Settings(database_url=migrated_db, redis_url=redis_url, sentry_dsn=None)


@pytest.fixture
def emails() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def client(settings: Settings, emails: FakeEmailSender) -> Iterator[TestClient]:
    app = create_app(settings)
    app.state.email_sender = emails
    with TestClient(app) as test_client:
        yield test_client


def request_code(client: TestClient, email: str = ANA) -> Any:
    return client.post("/api/auth/otp/request", json={"email": email})


def verify(client: TestClient, code: str, email: str = ANA) -> Any:
    return client.post("/api/auth/otp/verify", json={"email": email, "code": code})


def last_code(emails: FakeEmailSender) -> str:
    return code_in(emails.sent[-1].text)


@pytest.mark.req("AUTH-01")
def test_request_emails_a_6_digit_code_valid_for_10_minutes(
    client: TestClient, emails: FakeEmailSender, migrated_db: str
) -> None:
    response = request_code(client)

    assert response.status_code == 202
    assert len(emails.sent) == 1
    assert emails.sent[0].to == ANA
    code = last_code(emails)
    assert code in emails.sent[0].subject
    rows = query(
        migrated_db,
        f"SELECT code_hash, extract(epoch FROM expires_at - now()) FROM otps WHERE email = '{ANA}'",
    )
    assert len(rows) == 1
    code_hash, seconds_left = rows[0]
    assert code not in code_hash  # no banco fica só o hash
    assert 9 * 60 < seconds_left <= 10 * 60


@pytest.mark.req("AUTH-01")
def test_code_arrives_in_mailpit(settings: Settings) -> None:
    with DockerContainer(MAILPIT_IMAGE).with_exposed_ports(1025, 8025) as mailpit:
        host = mailpit.get_container_host_ip()
        api = f"http://{host}:{mailpit.get_exposed_port(8025)}/api/v1"
        wait_until_ready(api)
        settings = settings.model_copy(
            update={"smtp_host": host, "smtp_port": int(mailpit.get_exposed_port(1025))}
        )

        with TestClient(create_app(settings)) as client:
            assert request_code(client).status_code == 202
            messages = httpx.get(f"{api}/messages").json()["messages"]
            assert [m["To"][0]["Address"] for m in messages] == [ANA]
            body = httpx.get(f"{api}/message/{messages[0]['ID']}").json()["Text"]

            assert verify(client, code_in(body)).status_code == 204


def wait_until_ready(api: str) -> None:
    for _ in range(50):
        try:
            if httpx.get(f"{api}/messages").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise TimeoutError("Mailpit não respondeu")


@pytest.mark.req("AUTH-03")
def test_correct_code_is_accepted_only_once(client: TestClient, emails: FakeEmailSender) -> None:
    request_code(client)
    code = last_code(emails)

    assert verify(client, code).status_code == 204

    reused = verify(client, code)
    assert reused.status_code == 400
    assert reused.json() == {"code": "INVALID_CODE", "message": "Código inválido ou expirado"}


def test_wrong_code_is_refused_without_burning_the_right_one(
    client: TestClient, emails: FakeEmailSender
) -> None:
    request_code(client)
    code = last_code(emails)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"

    response = verify(client, wrong)

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CODE"
    assert verify(client, code).status_code == 204


def test_expired_code_is_refused(
    client: TestClient, emails: FakeEmailSender, migrated_db: str
) -> None:
    request_code(client)
    query(migrated_db, "UPDATE otps SET expires_at = now() - interval '1 second'")

    response = verify(client, last_code(emails))

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CODE"


def test_code_dies_after_5_wrong_attempts(
    client: TestClient, emails: FakeEmailSender, migrated_db: str
) -> None:
    request_code(client)
    # As 5 tentativas erradas, gravadas direto: pela API, o rate limit barraria a 6ª.
    query(migrated_db, "UPDATE otps SET attempts = 5")

    assert verify(client, last_code(emails)).status_code == 400


def test_only_the_latest_code_is_valid(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(otp, "generate_code", iter(["111111", "222222"]).__next__)
    request_code(client)
    request_code(client)

    assert verify(client, "111111").status_code == 400
    assert verify(client, "222222").status_code == 204


def test_email_case_and_spaces_do_not_matter(client: TestClient, emails: FakeEmailSender) -> None:
    request_code(client, email="Ana@Example.com")

    assert emails.sent[0].to == ANA
    assert verify(client, last_code(emails), email=" ana@EXAMPLE.com").status_code == 204


@pytest.mark.req("AUTH-02")
def test_sixth_code_request_for_the_same_email_is_rate_limited(client: TestClient) -> None:
    for _ in range(5):
        assert request_code(client).status_code == 202

    assert request_code(client).status_code == 429


@pytest.mark.req("AUTH-02")
def test_sixth_verify_attempt_is_rate_limited(client: TestClient, emails: FakeEmailSender) -> None:
    request_code(client)
    for _ in range(5):
        verify(client, "000000")

    response = verify(client, last_code(emails))

    assert response.status_code == 429
    assert response.json()["code"] == "TOO_MANY_ATTEMPTS"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/auth/otp/request", {"email": "nao-e-email"}),
        ("/api/auth/otp/verify", {"email": ANA, "code": "12a456"}),
        ("/api/auth/otp/verify", {"email": ANA, "code": "12345"}),
    ],
)
def test_invalid_input_is_rejected(client: TestClient, path: str, body: dict[str, str]) -> None:
    response = client.post(path, json=body)

    assert response.status_code == 422
