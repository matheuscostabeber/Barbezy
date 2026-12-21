"""Schema base: roles do banco, users, barbershops e members.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Roles sem login (NOLOGIN): nenhuma senha mora no código. Cada ambiente cria o seu usuário
# de login e dá a ele um destes papéis (ex.: GRANT app_user TO barbezy_api).
#   app_owner: dono das tabelas; quem roda as migrations.
#   app_user:  API e worker; lê e grava dados, obedece à RLS.
#   app_admin: crons entre barbearias e admin; ignora a RLS (BYPASSRLS).
CREATE_ROLES = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_owner') THEN
        CREATE ROLE app_owner NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_user') THEN
        CREATE ROLE app_user NOLOGIN NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_admin') THEN
        CREATE ROLE app_admin NOLOGIN BYPASSRLS;
    END IF;
END
$$;
"""

DATA_PRIVILEGES = "SELECT, INSERT, UPDATE, DELETE"


def uuid_pk() -> sa.Column[str]:
    return sa.Column(
        "id", UUID(as_uuid=False), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def timestamptz(name: str, nullable: bool = True) -> sa.Column[str]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    # btree_gist: exclusion constraint da agenda (T31). Aqui porque o banco de teste
    # (testcontainers) não roda o script de init do docker compose.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(CREATE_ROLES)
    op.execute("GRANT USAGE, CREATE ON SCHEMA public TO app_owner")
    op.execute("GRANT USAGE ON SCHEMA public TO app_user, app_admin")

    # Daqui em diante, tudo é criado como app_owner, que passa a ser o dono das tabelas.
    op.execute("SET ROLE app_owner")
    # Toda tabela futura do app_owner já nasce com acesso a dados para API e admin.
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public "
        f"GRANT {DATA_PRIVILEGES} ON TABLES TO app_user, app_admin"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public "
        "GRANT USAGE, SELECT ON SEQUENCES TO app_user, app_admin"
    )

    op.create_table(
        "users",
        uuid_pk(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text()),
        sa.Column("password_hash", sa.Text()),
        sa.Column("totp_secret_enc", sa.Text()),
        sa.Column("reminders_opt_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        timestamptz("anonymized_at"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    # E-mail é a chave do login por OTP: "Ana@x.com" e "ana@x.com" são a mesma pessoa.
    op.create_index("ux_users_email_lower", "users", [sa.text("lower(email)")], unique=True)

    op.create_table(
        "barbershops",
        uuid_pk(),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        timestamptz("slug_changed_at"),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("logo_url", sa.Text()),
        sa.Column("cover_url", sa.Text()),
        sa.Column("accent_color", sa.Text(), nullable=False),
        sa.Column("min_notice_min", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("max_advance_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("reschedule_window_min", sa.Integer(), nullable=False, server_default="240"),
        timestamptz("suspended_at"),
    )

    op.create_table(
        "members",
        uuid_pk(),
        sa.Column(
            "barbershop_id", UUID(as_uuid=False), sa.ForeignKey("barbershops.id"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=False), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("role IN ('owner', 'barber')", name="ck_members_role"),
        # Papéis acumuláveis: a mesma pessoa pode ser dona e barbeira, mas não duas vezes dona.
        sa.UniqueConstraint("barbershop_id", "user_id", "role", name="uq_members_user_role"),
    )
    op.create_index("ix_members_user_id", "members", ["user_id"])

    op.execute("RESET ROLE")


def downgrade() -> None:
    op.drop_table("members")
    op.drop_table("barbershops")
    op.drop_table("users")
    # DROP OWNED tira as permissões e os privilégios padrão; só então os roles podem sumir.
    # Um role por vez: com os três num comando só, o Postgres tenta apagar duas vezes o
    # privilégio padrão do app_owner (que cita os outros dois) e falha.
    for role in ("app_owner", "app_user", "app_admin"):
        op.execute(f"DROP OWNED BY {role}")
    op.execute("DROP ROLE IF EXISTS app_admin")
    op.execute("DROP ROLE IF EXISTS app_user")
    op.execute("DROP ROLE IF EXISTS app_owner")
    op.execute("DROP EXTENSION IF EXISTS btree_gist")
