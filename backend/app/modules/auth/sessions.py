"""Sessões de login: criar no login, encerrar no logout, listar e revogar (AUTH-06, AUTH-07).

POST   /api/auth/logout        → 204, revoga a sessão deste navegador e apaga o cookie
GET    /api/me/sessions        → aparelhos com sessão ativa (sem o token)
DELETE /api/me/sessions/{id}   → 204, revoga uma sessão da própria pessoa; 404 se não é dela
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.core.sessions import (
    SESSION_COOKIE,
    SESSION_TTL,
    CurrentSession,
    hash_token,
    new_token,
)
from app.core.tenancy import DbSession, current_session

# O User-Agent vem do navegador, sem limite de tamanho: corta para não encher o banco.
MAX_USER_AGENT_LENGTH = 255
# Uma pessoa não tem tantos aparelhos; o limite só impede uma lista sem fim.
MAX_LISTED_SESSIONS = 50

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
me_router = APIRouter(prefix="/api/me", tags=["auth"])

CurrentSessionDep = Annotated[CurrentSession, Depends(current_session)]


class SessionItem(BaseModel):
    # JSON da API em camelCase (userAgent), como o resto do contrato no design.
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    user_agent: str
    created_at: datetime
    last_used_at: datetime
    current: bool


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        path="/",
        # httponly: o JavaScript da página não lê o cookie, então um script injetado não
        # rouba a sessão. secure: só vai por HTTPS. lax: outro site não consegue mandar
        # um POST com este cookie (proteção contra CSRF).
        httponly=True,
        secure=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    # Os mesmos atributos do set_cookie: o navegador só apaga o cookie se eles baterem.
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=True, samesite="lax")


async def revoke_presented_session(session: AsyncSession, request: Request) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await session.execute(
            text(
                "UPDATE sessions SET revoked_at = now() "
                "WHERE token_hash = :token_hash AND revoked_at IS NULL"
            ),
            {"token_hash": hash_token(token)},
        )


async def finish_login(
    session: AsyncSession, request: Request, response: Response, user_id: UUID
) -> None:
    """Único caminho que cria sessão: todo login (código, Google) termina aqui.

    O token que o navegador já trazia é revogado e um novo é gerado. Se alguém tivesse
    plantado um token conhecido no navegador antes do login (fixação de sessão), ele
    não vale depois.
    """
    await revoke_presented_session(session, request)
    token = new_token()
    user_agent = request.headers.get("user-agent", "")[:MAX_USER_AGENT_LENGTH]
    await session.execute(
        text(
            "INSERT INTO sessions (user_id, token_hash, expires_at, user_agent) "
            "VALUES (CAST(:user_id AS uuid), :token_hash, now() + :ttl, :user_agent)"
        ),
        {
            "user_id": str(user_id),
            "token_hash": hash_token(token),
            "ttl": SESSION_TTL,
            "user_agent": user_agent,
        },
    )
    set_session_cookie(response, token)


@auth_router.post("/logout", status_code=204)
async def logout(request: Request, session: DbSession) -> Response:
    # 204 mesmo sem sessão válida: o objetivo (sair) já está cumprido.
    await revoke_presented_session(session, request)
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@me_router.get("/sessions")
async def list_sessions(current: CurrentSessionDep, session: DbSession) -> list[SessionItem]:
    rows = await session.execute(
        text(
            "SELECT id, user_agent, created_at, last_used_at FROM sessions "
            "WHERE user_id = CAST(:user_id AS uuid) "
            "AND revoked_at IS NULL AND expires_at > now() "
            "ORDER BY last_used_at DESC LIMIT :limit"
        ),
        {"user_id": str(current.user_id), "limit": MAX_LISTED_SESSIONS},
    )
    return [
        SessionItem(
            id=row.id,
            user_agent=row.user_agent,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            current=UUID(str(row.id)) == current.id,
        )
        for row in rows
    ]


@me_router.delete("/sessions/{session_id}", status_code=204)
async def revoke_session(
    session_id: UUID, current: CurrentSessionDep, session: DbSession
) -> Response:
    # O filtro por user_id é a autorização: a sessão de outra pessoa dá 404, igual a
    # um id que não existe, sem confirmar que ele existe.
    revoked = (
        await session.execute(
            text(
                "UPDATE sessions SET revoked_at = now() "
                "WHERE id = :id AND user_id = CAST(:user_id AS uuid) AND revoked_at IS NULL "
                "RETURNING id"
            ),
            {"id": session_id, "user_id": str(current.user_id)},
        )
    ).one_or_none()
    if revoked is None:
        raise not_found()
    response = Response(status_code=204)
    if session_id == current.id:
        clear_session_cookie(response)
    return response
