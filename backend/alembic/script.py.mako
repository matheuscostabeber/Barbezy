"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
${imports if imports else ""}
revision: str = ${repr(up_revision)}
down_revision: str | None = ${repr(down_revision)}
branch_labels: str | Sequence[str] | None = ${repr(branch_labels)}
depends_on: str | Sequence[str] | None = ${repr(depends_on)}


def upgrade() -> None:
    # Tudo criado como app_owner: ele fica dono, e a API (app_user) recebe acesso pelos
    # privilégios padrão da 0001. Sem isso, a tabela nasce sem acesso para a API.
    op.execute("SET ROLE app_owner")
    ${upgrades if upgrades else "pass"}
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET ROLE app_owner")
    ${downgrades if downgrades else "pass"}
    op.execute("RESET ROLE")
