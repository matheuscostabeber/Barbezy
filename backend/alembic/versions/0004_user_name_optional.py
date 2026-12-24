"""Nome do usuário opcional: a conta nasce no primeiro login por código, só com o e-mail.

O cliente informa o nome ao confirmar o primeiro agendamento (AGD-12).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    op.alter_column("users", "name", nullable=True)
    op.execute("RESET ROLE")


def downgrade() -> None:
    # No schema antigo o nome é obrigatório: conta sem nome volta com texto vazio.
    op.execute("SET ROLE app_owner")
    op.execute("UPDATE users SET name = '' WHERE name IS NULL")
    op.alter_column("users", "name", nullable=False)
    op.execute("RESET ROLE")
