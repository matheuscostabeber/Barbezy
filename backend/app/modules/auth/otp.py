"""Login do cliente por código enviado por e-mail (AUTH-01, AUTH-03).

POST /api/auth/otp/request {email}        → 202 e um código de 6 dígitos no e-mail
POST /api/auth/otp/verify  {email, code}  → 204 e o cookie de sessão se o código vale;
                                            400 INVALID_CODE se não

O código vale 10 minutos e uma vez só; só o último código pedido para o e-mail vale.
O primeiro login cria a conta; todo login termina em finish_login (AUTH-06).
"""

import hashlib
import hmac
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text

from app.core.email import EmailMessage, EmailSenderDep
from app.core.rate_limit import RateLimiterDep, client_ip, limit_by_ip
from app.core.tenancy import DbSession
from app.modules.auth.sessions import finish_login

CODE_TTL_MINUTES = 10
# Erros seguidos que matam o código. O rate limit (5 tentativas em 15 min) já barra antes;
# este limite protege o código mesmo se o rate limit for contornado.
MAX_WRONG_ATTEMPTS = 5

router = APIRouter(prefix="/api/auth/otp", tags=["auth"])


class OtpRequest(BaseModel):
    email: EmailStr


class OtpVerify(BaseModel):
    email: EmailStr
    code: Annotated[str, Field(pattern=r"^\d{6}$")]


def normalize_email(email: str) -> str:
    return email.strip().lower()


def generate_code() -> str:
    # secrets, não random: o random é previsível para quem vê alguns números seguidos.
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(secret_key: str, email: str, code: str) -> str:
    """HMAC-SHA256 do código com a chave secreta do servidor.

    Só há 1 milhão de códigos possíveis: um SHA-256 simples seria quebrado testando todos em
    segundos por quem lesse o banco. Sem a chave (que não fica no banco), o hash não serve.
    """
    return hmac.new(secret_key.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def secret_key(request: Request) -> str:
    key: str = request.app.state.settings.secret_key
    return key


SecretKey = Annotated[str, Depends(secret_key)]


def invalid_code() -> JSONResponse:
    # Devolvido, e não lançado como ApiError: uma exceção desfaria a transação, e a contagem
    # de erros do código precisa ser gravada. Mesma resposta para errado, expirado e usado,
    # para não dar pistas a quem está chutando.
    return JSONResponse(
        status_code=400,
        content={"code": "INVALID_CODE", "message": "Código inválido ou expirado"},
    )


@router.post("/request", status_code=202)
async def request_code(
    body: OtpRequest,
    request: Request,
    session: DbSession,
    limiter: RateLimiterDep,
    email_sender: EmailSenderDep,
    key: SecretKey,
) -> Response:
    email = normalize_email(body.email)
    # Contadores próprios do pedido de código: barram encher a caixa de alguém de e-mails
    # (por e-mail) e mandar códigos para muitos endereços (por IP), sem gastar as
    # tentativas de login do verify.
    await limiter.hit("otp_request_ip", client_ip(request))
    await limiter.hit("otp_request_email", email)

    code = generate_code()
    await session.execute(
        text(
            "INSERT INTO otps (email, code_hash, expires_at) "
            "VALUES (:email, :code_hash, now() + make_interval(mins => :minutes))"
        ),
        {"email": email, "code_hash": hash_code(key, email, code), "minutes": CODE_TTL_MINUTES},
    )
    # Responde 202 mesmo para e-mail sem conta: a resposta não revela quem é cliente.
    await email_sender.send(
        EmailMessage(
            to=email,
            subject=f"Seu código de acesso: {code}",
            text=(
                f"Seu código para entrar no Barbezy é {code}.\n\n"
                f"Ele vale por {CODE_TTL_MINUTES} minutos e pode ser usado uma vez.\n"
                "Se não foi você que pediu, ignore este e-mail."
            ),
        )
    )
    return Response(status_code=202)


@router.post("/verify", status_code=204, dependencies=[Depends(limit_by_ip)])
async def verify_code(
    body: OtpVerify,
    request: Request,
    session: DbSession,
    limiter: RateLimiterDep,
    key: SecretKey,
) -> Response:
    email = normalize_email(body.email)
    await limiter.hit("identifier", email)

    # Só o código mais recente do e-mail conta. FOR UPDATE: com dois verifies ao mesmo
    # tempo, o segundo espera o primeiro terminar e já vê o código como usado.
    otp = (
        await session.execute(
            text(
                "SELECT id, code_hash, "
                "used_at IS NULL AND expires_at > now() AND attempts < :max_attempts AS usable "
                "FROM otps WHERE lower(email) = :email "
                "ORDER BY expires_at DESC LIMIT 1 FOR UPDATE"
            ),
            {"email": email, "max_attempts": MAX_WRONG_ATTEMPTS},
        )
    ).one_or_none()
    if otp is None or not otp.usable:
        return invalid_code()

    # compare_digest leva o mesmo tempo acertando ou errando o 1º caractere: o tempo da
    # resposta não ajuda a descobrir o hash aos poucos.
    if not hmac.compare_digest(hash_code(key, email, body.code), otp.code_hash):
        await session.execute(
            text("UPDATE otps SET attempts = attempts + 1 WHERE id = :id"), {"id": otp.id}
        )
        return invalid_code()

    await session.execute(text("UPDATE otps SET used_at = now() WHERE id = :id"), {"id": otp.id})

    # Primeiro login cria a conta só com o e-mail; o nome vem na confirmação (AGD-12).
    # ON CONFLICT: dois logins ao mesmo tempo não criam duas contas para o mesmo e-mail.
    await session.execute(
        text("INSERT INTO users (email) VALUES (:email) ON CONFLICT ((lower(email))) DO NOTHING"),
        {"email": email},
    )
    user_id = (
        await session.execute(
            text("SELECT id FROM users WHERE lower(email) = :email"), {"email": email}
        )
    ).scalar_one()
    response = Response(status_code=204)
    await finish_login(session, request, response, UUID(str(user_id)))
    return response
