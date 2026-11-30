"""Tabelas da trilha B ([B19]), como no Classes-bike-rent.pdf: LOCACAO,
COMPROVANTE_VIAGEM (FK única para a locação) e REPORTE_AVARIA; e a FK
PAGAMENTO.LOCACAO_ID -> LOCACAO, pendente da [C16].

Índices das colunas que as consultas dos atributos derivados filtram ([A21])
e da corrida ativa do usuário.

Revision ID: 0005_trilha_b
Revises: 0004_operador_fk
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005_trilha_b'
down_revision: Union[str, Sequence[str], None] = '0004_operador_fk'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('locacao',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('data_hora_inicio', sa.DateTime(timezone=True), nullable=False),
    sa.Column('data_hora_fim', sa.DateTime(timezone=True), nullable=True),
    sa.Column('minutos_pacote', sa.Integer(), nullable=False),
    sa.Column('valor_total', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('duracao_minutos', sa.Integer(), nullable=True),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('bicicleta_id', sa.Integer(), nullable=False),
    sa.Column('estacao_origem_id', sa.Integer(), nullable=False),
    sa.Column('estacao_destino_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['bicicleta_id'], ['bicicleta.id'], name=op.f('fk_locacao_bicicleta_id_bicicleta')),
    sa.ForeignKeyConstraint(['estacao_destino_id'], ['estacao.id'], name=op.f('fk_locacao_estacao_destino_id_estacao')),
    sa.ForeignKeyConstraint(['estacao_origem_id'], ['estacao.id'], name=op.f('fk_locacao_estacao_origem_id_estacao')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_locacao_usuario_id_usuario')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_locacao'))
    )
    op.create_index('ix_locacao_ativa_por_usuario', 'locacao', ['usuario_id'], unique=False, postgresql_where=sa.text('data_hora_fim IS NULL'))
    op.create_index(op.f('ix_locacao_bicicleta_id'), 'locacao', ['bicicleta_id'], unique=False)
    op.create_index(op.f('ix_locacao_data_hora_inicio'), 'locacao', ['data_hora_inicio'], unique=False)
    op.create_index(op.f('ix_locacao_estacao_destino_id'), 'locacao', ['estacao_destino_id'], unique=False)
    op.create_index(op.f('ix_locacao_estacao_origem_id'), 'locacao', ['estacao_origem_id'], unique=False)
    op.create_index(op.f('ix_locacao_usuario_id'), 'locacao', ['usuario_id'], unique=False)
    op.create_table('reporte_avaria',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('descricao', sa.String(length=500), nullable=False),
    sa.Column('data_hora', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=15), nullable=False),
    sa.Column('bicicleta_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['bicicleta_id'], ['bicicleta.id'], name=op.f('fk_reporte_avaria_bicicleta_id_bicicleta')),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_reporte_avaria_usuario_id_usuario')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reporte_avaria'))
    )
    op.create_index(op.f('ix_reporte_avaria_bicicleta_id'), 'reporte_avaria', ['bicicleta_id'], unique=False)
    op.create_index(op.f('ix_reporte_avaria_usuario_id'), 'reporte_avaria', ['usuario_id'], unique=False)
    op.create_table('comprovante_viagem',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('data_emissao', sa.DateTime(timezone=True), nullable=False),
    sa.Column('resumo_trajeto', sa.Text(), nullable=False),
    sa.Column('tarifa_aplicada', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('locacao_id', sa.Integer(), nullable=False),
    sa.Column('pagamento_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['locacao_id'], ['locacao.id'], name=op.f('fk_comprovante_viagem_locacao_id_locacao')),
    sa.ForeignKeyConstraint(['pagamento_id'], ['pagamento.id'], name=op.f('fk_comprovante_viagem_pagamento_id_pagamento')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_comprovante_viagem')),
    sa.UniqueConstraint('locacao_id', name=op.f('uq_comprovante_viagem_locacao_id'))
    )
    op.create_index(op.f('ix_comprovante_viagem_pagamento_id'), 'comprovante_viagem', ['pagamento_id'], unique=False)
    op.create_foreign_key(op.f('fk_pagamento_locacao_id_locacao'), 'pagamento', 'locacao', ['locacao_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('fk_pagamento_locacao_id_locacao'), 'pagamento', type_='foreignkey')
    op.drop_index(op.f('ix_comprovante_viagem_pagamento_id'), table_name='comprovante_viagem')
    op.drop_table('comprovante_viagem')
    op.drop_index(op.f('ix_reporte_avaria_usuario_id'), table_name='reporte_avaria')
    op.drop_index(op.f('ix_reporte_avaria_bicicleta_id'), table_name='reporte_avaria')
    op.drop_table('reporte_avaria')
    op.drop_index(op.f('ix_locacao_usuario_id'), table_name='locacao')
    op.drop_index(op.f('ix_locacao_estacao_origem_id'), table_name='locacao')
    op.drop_index(op.f('ix_locacao_estacao_destino_id'), table_name='locacao')
    op.drop_index(op.f('ix_locacao_data_hora_inicio'), table_name='locacao')
    op.drop_index(op.f('ix_locacao_bicicleta_id'), table_name='locacao')
    op.drop_index('ix_locacao_ativa_por_usuario', table_name='locacao', postgresql_where=sa.text('data_hora_fim IS NULL'))
    op.drop_table('locacao')
