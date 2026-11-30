"""Índices das consultas agregadas do relatório ([A19]): locacao(data_hora_inicio,
estacao_origem_id) e pagamento(data_hora).

Revision ID: 0006_indices_relatorio
Revises: 0005_trilha_b
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006_indices_relatorio'
down_revision: Union[str, Sequence[str], None] = '0005_trilha_b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index('ix_locacao_periodo_estacao', 'locacao', ['data_hora_inicio', 'estacao_origem_id'], unique=False)
    op.create_index('ix_pagamento_data_hora', 'pagamento', ['data_hora'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_pagamento_data_hora', table_name='pagamento')
    op.drop_index('ix_locacao_periodo_estacao', table_name='locacao')
