"""Identidade: login com Google, sessões e códigos OTP.

Tabelas globais, sem barbershop_id e sem RLS de tenant: o login acontece antes
de existir uma barbearia no contexto.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def uuid_pk() -> sa.Column[str]:
    return sa.Column(
        "id", UUID(as_uuid=False), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def user_fk() -> sa.Column[str]:
    return sa.Column("user_id", UUID(as_uuid=False), sa.ForeignKey("users.id"), nullable=False)


def timestamptz(name: str, nullable: bool = True, now: bool = False) -> sa.Column[str]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.func.now() if now else None,
    )


def upgrade() -> None:
    op.execute("SET ROLE app_owner")

    op.create_table(
        "identities",
        uuid_pk(),
        user_fk(),
        sa.Column("provider", sa.Text(), nullable=False),
        # "sub" é o id fixo da pessoa no Google; o e-mail lá pode mudar, o sub não.
        sa.Column("sub", sa.Text(), nullable=False),
        sa.CheckConstraint("provider IN ('google')", name="ck_identities_provider"),
        sa.UniqueConstraint("provider", "sub", name="uq_identities_provider_sub"),
    )
    op.create_index("ix_identities_user_id", "identities", ["user_id"])

    op.create_table(
        "sessions",
        uuid_pk(),
        user_fk(),
        # Só o SHA-256 do token do cookie: quem ler o banco não consegue entrar como ninguém.
        sa.Column("token_hash", sa.Text(), nullable=False),
        timestamptz("created_at", nullable=False, now=True),
        timestamptz("last_used_at", nullable=False, now=True),
        timestamptz("expires_at", nullable=False),
        timestamptz("revoked_at"),
        sa.Column("user_agent", sa.Text(), nullable=False),
        # Único: cada requisição acha a sessão pelo hash, e o índice deixa a busca rápida.
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
    )
    # Lista "minhas sessões" no painel (AUTH-07).
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    op.create_table(
        "otps",
        uuid_pk(),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        timestamptz("expires_at", nullable=False),
        timestamptz("used_at"),
    )
    # A verificação busca o código mais recente do e-mail, sem diferenciar maiúsculas.
    op.create_index("ix_otps_email_lower", "otps", [sa.text("lower(email)")])

    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET ROLE app_owner")
    op.drop_table("otps")
    op.drop_table("sessions")
    op.drop_table("identities")
    op.execute("RESET ROLE")
