"""Isolamento por barbearia em cada requisição (AUTH-08, AUTH-09).

Cadeia de dependências de uma rota de barbearia:
    db_session -> tenant_session -> current_member
    db_session -> current_session -> current_user_id -> current_member
Uma transação por requisição, como app_user, com a barbearia do caminho no contexto da RLS.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import not_found, unauthenticated
from app.core.sessions import SESSION_COOKIE, CurrentSession, find_session


@dataclass(frozen=True)
class CurrentMember:
    user_id: UUID
    barbershop_id: UUID
    roles: frozenset[str]  # papéis acumuláveis: {"owner"}, {"barber"} ou os dois


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Uma transação por requisição: commit se a rota terminar bem, rollback se der erro."""
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session, session.begin():
        # A API sempre age como app_user, que obedece à RLS, mesmo que o usuário de login
        # do banco tenha mais poder (como o administrador do Postgres na máquina local).
        await session.execute(text("SET LOCAL ROLE app_user"))
        yield session


# scope="function": o commit acontece ANTES de a resposta sair. No padrão do FastAPI
# ("request"), ele roda depois; se o commit falhar, o cliente já teria recebido "sucesso".
# Use sempre DbSession, nunca Depends(db_session) direto.
DbSession = Annotated[AsyncSession, Depends(db_session, scope="function")]


async def tenant_session(barbershop_id: UUID, session: DbSession) -> AsyncSession:
    # set_config(..., true) vale só até o fim da transação, como SET LOCAL; e, ao contrário
    # do SET LOCAL, aceita o id como parâmetro (sem montar SQL com texto do usuário).
    await session.execute(
        text("SELECT set_config('app.barbershop_id', :barbershop_id, true)"),
        {"barbershop_id": str(barbershop_id)},
    )
    return session


async def session_token(request: Request) -> str:
    """Token do cookie. Sem cookie, 401 antes de abrir transação no banco."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise unauthenticated()
    return token


async def current_session(
    token: Annotated[str, Depends(session_token)], session: DbSession
) -> CurrentSession:
    """Sessão do cookie. 401 com token desconhecido, revogado ou vencido."""
    found = await find_session(session, token)
    if found is None:
        raise unauthenticated()
    return found


async def current_user_id(
    current: Annotated[CurrentSession, Depends(current_session)],
) -> UUID:
    """Usuário logado. Rotas de barbearia chegam aqui por current_member."""
    return current.user_id


async def current_member(
    barbershop_id: UUID,
    user_id: Annotated[UUID, Depends(current_user_id)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> CurrentMember:
    result = await session.execute(
        text(
            "SELECT role FROM members "
            "WHERE barbershop_id = :barbershop_id AND user_id = CAST(:user_id AS uuid) AND active"
        ),
        {"barbershop_id": barbershop_id, "user_id": str(user_id)},
    )
    roles = frozenset(result.scalars())
    if not roles:
        # 404, não 403: um 403 confirmaria que a barbearia existe para quem não é da casa.
        raise not_found()
    return CurrentMember(user_id=user_id, barbershop_id=barbershop_id, roles=roles)
