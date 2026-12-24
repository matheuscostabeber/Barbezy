"""Sessão de login no servidor (AUTH-06, AUTH-07).

O navegador guarda um token aleatório num cookie httpOnly; o banco guarda só o SHA-256
dele. Cada requisição procura a sessão pelo hash e recusa a revogada ou vencida
(a dependência que faz isso é `current_session`, em app.core.tenancy).
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

SESSION_COOKIE = "session"
SESSION_TTL = timedelta(days=30)


@dataclass(frozen=True)
class CurrentSession:
    id: UUID
    user_id: UUID


def new_token() -> str:
    # 32 bytes do gerador seguro: impossível de adivinhar, ao contrário de um id sequencial.
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # SHA-256 simples basta aqui (no código OTP foi preciso HMAC): o token tem 256 bits
    # aleatórios, então testar todos os tokens possíveis contra o hash é inviável.
    return hashlib.sha256(token.encode()).hexdigest()


async def find_session(session: AsyncSession, token: str) -> CurrentSession | None:
    """A sessão do token, se ainda vale; marca o último uso na mesma consulta."""
    row = (
        await session.execute(
            text(
                "UPDATE sessions SET last_used_at = now() "
                "WHERE token_hash = :token_hash AND revoked_at IS NULL AND expires_at > now() "
                "RETURNING id, user_id"
            ),
            {"token_hash": hash_token(token)},
        )
    ).one_or_none()
    if row is None:
        return None
    return CurrentSession(id=UUID(str(row.id)), user_id=UUID(str(row.user_id)))
