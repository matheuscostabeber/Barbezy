"""T21 / AUTH-06, AUTH-07: sessão no banco, cookie seguro de 30 dias e revogação."""

import hashlib
import re
from collections.abc import Callable, Iterator
from http.cookies import SimpleCookie

import httpx2
import pytest
from fastapi.testclient import TestClient
from support import query

from app.core.config import Settings
from app.core.email import EmailMessage
from app.main import create_app

ANA = "ana@example.com"
BIA = "bia@example.com"
THIRTY_DAYS = 30 * 24 * 60 * 60


class FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


@pytest.fixture
def settings(migrated_db: str, redis_url: str) -> Settings:
    return Settings(database_url=migrated_db, redis_url=redis_url, sentry_dsn=None)


@pytest.fixture
def emails() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def app_factory(settings: Settings, emails: FakeEmailSender) -> Iterator[list[TestClient]]:
    """Cada cliente é um navegador diferente, com os próprios cookies."""
    clients: list[TestClient] = []
    yield clients
    for client in clients:
        client.__exit__(None, None, None)


def browser(settings: Settings, emails: FakeEmailSender, opened: list[TestClient]) -> TestClient:
    app = create_app(settings)
    app.state.email_sender = emails
    # https: o cookie é Secure, e o navegador (como o httpx) só o devolve em HTTPS.
    client = TestClient(app, base_url="https://testserver", headers={"User-Agent": "Firefox"})
    client.__enter__()
    opened.append(client)
    return client


@pytest.fixture
def new_browser(
    settings: Settings, emails: FakeEmailSender, app_factory: list[TestClient]
) -> Iterator[Callable[[], TestClient]]:
    yield lambda: browser(settings, emails, app_factory)


def login(client: TestClient, emails: FakeEmailSender, email: str = ANA) -> httpx2.Response:
    assert client.post("/api/auth/otp/request", json={"email": email}).status_code == 202
    match = re.search(r"\b(\d{6})\b", emails.sent[-1].text)
    assert match
    return client.post("/api/auth/otp/verify", json={"email": email, "code": match.group(1)})


def session_cookie(response: httpx2.Response) -> SimpleCookie:
    header = response.headers["set-cookie"]
    cookie: SimpleCookie = SimpleCookie()
    cookie.load(header)
    return cookie


def my_sessions(client: TestClient) -> httpx2.Response:
    return client.get("/api/me/sessions")


@pytest.mark.req("AUTH-06")
def test_login_creates_a_session_and_a_secure_30_day_cookie(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender, migrated_db: str
) -> None:
    client = new_browser()

    response = login(client, emails)

    assert response.status_code == 204
    morsel = session_cookie(response)["session"]
    assert morsel["httponly"] is True
    assert morsel["secure"] is True
    assert morsel["samesite"].lower() == "lax"
    assert morsel["path"] == "/"
    assert int(morsel["max-age"]) == THIRTY_DAYS

    # No banco fica o SHA-256 do token, nunca o token; e a sessão vence em 30 dias.
    token = morsel.value
    [(stored_hash, seconds_left, user_agent)] = query(
        migrated_db,
        "SELECT token_hash, extract(epoch FROM expires_at - now()), user_agent FROM sessions",
    )
    assert stored_hash == hashlib.sha256(token.encode()).hexdigest()
    assert stored_hash != token
    assert THIRTY_DAYS - 60 < seconds_left <= THIRTY_DAYS
    assert user_agent == "Firefox"

    assert my_sessions(client).status_code == 200


@pytest.mark.req("AUTH-06")
def test_first_login_creates_the_account_without_a_name(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender, migrated_db: str
) -> None:
    login(new_browser(), emails, email=" Ana@Example.com ")
    login(new_browser(), emails, email="ana@example.com")

    # Uma conta só (e-mail sem diferença de maiúsculas); o nome vem na confirmação (AGD-12).
    assert query(migrated_db, "SELECT email, name FROM users") == [("ana@example.com", None)]
    assert query(migrated_db, "SELECT count(*) FROM sessions") == [(2,)]


@pytest.mark.req("AUTH-06")
def test_wrong_code_creates_no_session(
    new_browser: Callable[[], TestClient], migrated_db: str
) -> None:
    client = new_browser()
    client.post("/api/auth/otp/request", json={"email": ANA})

    response = client.post("/api/auth/otp/verify", json={"email": ANA, "code": "000000"})

    assert response.status_code == 400
    assert "set-cookie" not in response.headers
    assert query(migrated_db, "SELECT count(*) FROM sessions") == [(0,)]


@pytest.mark.req("AUTH-06")
def test_each_login_gets_a_new_token_and_drops_the_old_one(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender
) -> None:
    # Fixação de sessão: um token que já estava no navegador antes do login não vale depois.
    client = new_browser()
    first = session_cookie(login(client, emails))["session"].value
    second = session_cookie(login(client, emails))["session"].value
    assert first != second

    stale = new_browser()
    stale.cookies.set("session", first, domain="testserver.local")
    assert my_sessions(stale).status_code == 401
    assert my_sessions(client).status_code == 200


@pytest.mark.req("AUTH-07")
def test_request_without_or_with_unknown_cookie_is_401(
    new_browser: Callable[[], TestClient],
) -> None:
    client = new_browser()
    assert my_sessions(client).status_code == 401

    client.cookies.set("session", "token-inventado", domain="testserver.local")
    response = my_sessions(client)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


@pytest.mark.req("AUTH-07")
def test_revoked_session_gets_401(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender
) -> None:
    phone = new_browser()
    laptop = new_browser()
    login(phone, emails)
    login(laptop, emails)

    sessions = my_sessions(laptop).json()
    assert len(sessions) == 2
    phone_session = next(item for item in sessions if not item["current"])

    # Pelo notebook, a pessoa revoga a sessão do celular.
    assert laptop.delete(f"/api/me/sessions/{phone_session['id']}").status_code == 204

    assert my_sessions(phone).status_code == 401
    assert my_sessions(laptop).status_code == 200
    assert [item["current"] for item in my_sessions(laptop).json()] == [True]


@pytest.mark.req("AUTH-07")
def test_expired_session_gets_401(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender, migrated_db: str
) -> None:
    client = new_browser()
    login(client, emails)

    query(migrated_db, "UPDATE sessions SET expires_at = now() - interval '1 second'")

    assert my_sessions(client).status_code == 401


@pytest.mark.req("AUTH-07")
def test_logout_revokes_the_session_and_clears_the_cookie(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender, migrated_db: str
) -> None:
    client = new_browser()
    token = session_cookie(login(client, emails))["session"].value

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert session_cookie(response)["session"].value == ""
    assert query(migrated_db, "SELECT revoked_at IS NOT NULL FROM sessions") == [(True,)]
    # Mesmo quem guardou o token antigo não entra mais com ele.
    client.cookies.set("session", token, domain="testserver.local")
    assert my_sessions(client).status_code == 401


@pytest.mark.req("AUTH-07")
def test_cannot_revoke_someone_elses_session(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender
) -> None:
    ana = new_browser()
    bia = new_browser()
    login(ana, emails, ANA)
    login(bia, emails, BIA)
    [bia_session] = my_sessions(bia).json()

    # 404, e não 403: a resposta não confirma que o id existe.
    assert ana.delete(f"/api/me/sessions/{bia_session['id']}").status_code == 404
    assert my_sessions(bia).status_code == 200


@pytest.mark.req("AUTH-07")
def test_session_list_shows_device_and_dates_but_never_the_token(
    new_browser: Callable[[], TestClient], emails: FakeEmailSender
) -> None:
    client = new_browser()
    login(client, emails)

    [item] = my_sessions(client).json()

    assert set(item) == {"id", "userAgent", "createdAt", "lastUsedAt", "current"}
    assert item["userAgent"] == "Firefox"
    assert item["current"] is True
