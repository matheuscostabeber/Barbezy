"""RLS por barbearia em members.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A barbearia do contexto, definida pela API em cada transação (T8). NULLIF: numa conexão
# reaproveitada, a variável volta como '' depois da transação; '' vira NULL e NULL não
# combina com nenhuma linha. Sem contexto, a API não vê nada, em vez de ver tudo.
CURRENT_SHOP = "NULLIF(current_setting('app.barbershop_id', true), '')::uuid"


def enable_tenant_isolation(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    # FORCE: a regra vale até para o dono da tabela (app_owner), não só para a API.
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    # USING filtra o que se lê, altera e apaga; WITH CHECK barra gravar linha de outra barbearia.
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING (barbershop_id = {CURRENT_SHOP}) "
        f"WITH CHECK (barbershop_id = {CURRENT_SHOP})"
    )


def disable_tenant_isolation(table: str) -> None:
    op.execute(f"DROP POLICY tenant_isolation ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    enable_tenant_isolation("members")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET ROLE app_owner")
    disable_tenant_isolation("members")
    op.execute("RESET ROLE")
