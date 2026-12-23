"""T18: tabelas de identidade (Google), sessões e códigos OTP (AUTH-06)."""

import pytest
from support import query

NEW_USER = "WITH u AS (INSERT INTO users (name, email) VALUES ('Ana', '{email}') RETURNING id) "


def insert_identity(url: str, email: str, provider: str, sub: str) -> None:
    query(
        url,
        NEW_USER.format(email=email)
        + "INSERT INTO identities (user_id, provider, sub) "
        + f"SELECT id, '{provider}', '{sub}' FROM u",
    )


def insert_session(url: str, email: str, token_hash: str) -> list[tuple[object, ...]]:
    return query(
        url,
        NEW_USER.format(email=email)
        + "INSERT INTO sessions (user_id, token_hash, expires_at, user_agent) "
        f"SELECT id, '{token_hash}', now() + interval '30 days', 'Firefox' FROM u "
        "RETURNING created_at = last_used_at, revoked_at",
    )


def test_identity_is_unique_per_provider_and_sub(migrated_db: str) -> None:
    insert_identity(migrated_db, "ana@example.com", "google", "google-123")

    # O mesmo "sub" do Google não pode apontar para duas contas.
    with pytest.raises(Exception, match="duplicate key.*uq_identities_provider_sub"):
        insert_identity(migrated_db, "bia@example.com", "google", "google-123")

    insert_identity(migrated_db, "caio@example.com", "google", "google-456")


def test_identity_provider_is_only_google(migrated_db: str) -> None:
    with pytest.raises(Exception, match="check constraint.*ck_identities_provider"):
        insert_identity(migrated_db, "ana@example.com", "facebook", "fb-1")


def test_session_token_hash_is_unique(migrated_db: str) -> None:
    created = insert_session(migrated_db, "ana@example.com", "a" * 64)
    # Nasce usada agora e não revogada.
    assert created == [(True, None)]

    with pytest.raises(Exception, match="duplicate key.*uq_sessions_token_hash"):
        insert_session(migrated_db, "bia@example.com", "a" * 64)


def test_session_requires_expiry(migrated_db: str) -> None:
    with pytest.raises(Exception, match="null value.*expires_at"):
        query(
            migrated_db,
            NEW_USER.format(email="ana@example.com")
            + "INSERT INTO sessions (user_id, token_hash, user_agent) SELECT id, 'h', 'x' FROM u",
        )


def test_otp_starts_with_zero_attempts_and_unused(migrated_db: str) -> None:
    rows = query(
        migrated_db,
        "INSERT INTO otps (email, code_hash, expires_at) "
        "VALUES ('ana@example.com', 'hash', now() + interval '10 minutes') "
        "RETURNING attempts, used_at",
    )

    assert rows == [(0, None)]


def test_identity_tables_have_no_tenant_and_app_user_uses_them(migrated_db: str) -> None:
    # São globais: o login acontece antes de existir barbearia no contexto.
    columns = query(
        migrated_db,
        "SELECT table_name FROM information_schema.columns "
        "WHERE column_name = 'barbershop_id' "
        "AND table_name IN ('identities', 'sessions', 'otps')",
    )
    assert columns == []

    rows = query(
        migrated_db,
        "SET ROLE app_user",
        "INSERT INTO otps (email, code_hash, expires_at) "
        "VALUES ('ana@example.com', 'hash', now() + interval '10 minutes')",
        "SELECT count(*) FROM otps",
    )
    assert rows == [(1,)]
