"""FK REDISTRIBUICAO_FROTA.OPERADOR_ID -> USUARIO.ID, pendente da [A17] até a
tabela USUARIO existir ([C16]).

Revision ID: 0004_operador_fk
Revises: 0003_trilha_c
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_operador_fk"
down_revision: Union[str, Sequence[str], None] = "0003_trilha_c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_foreign_key(
        op.f("fk_redistribuicao_frota_operador_id_usuario"),
        "redistribuicao_frota", "usuario", ["operador_id"], ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_redistribuicao_frota_operador_id_usuario"),
        "redistribuicao_frota", type_="foreignkey",
    )
