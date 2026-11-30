"""Tabelas da trilha A ([A17]), como no Classes-bike-rent.pdf: ESTACAO,
BICICLETA, EVENTO_AUDITORIA, REDISTRIBUICAO_FROTA e REDISTRIBUICAO_ITEM.

Tamanhos de texto iguais a dominio/tamanhos.py ([A24]); horários TIMESTAMPTZ.
REDISTRIBUICAO_FROTA.OPERADOR_ID ainda sem FK: a tabela USUARIO é da [C16].

Revision ID: 0002_trilha_a
Revises: 0001_inicial
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002_trilha_a'
down_revision: Union[str, Sequence[str], None] = '0001_inicial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('estacao',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('nome', sa.String(length=100), nullable=False),
    sa.Column('endereco', sa.String(length=200), nullable=False),
    sa.Column('capacidade_total', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=15), nullable=False),
    sa.Column('latitude', sa.Double(), nullable=True),
    sa.Column('longitude', sa.Double(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_estacao'))
    )
    op.create_table('evento_auditoria',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('data_hora', sa.DateTime(timezone=True), nullable=False),
    sa.Column('usuario_email', sa.String(length=254), nullable=False),
    sa.Column('tipo_entidade', sa.String(length=10), nullable=False),
    sa.Column('entidade_id', sa.Integer(), nullable=False),
    sa.Column('status_anterior', sa.String(length=40), nullable=False),
    sa.Column('status_novo', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evento_auditoria'))
    )
    op.create_table('bicicleta',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('qr_code', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=15), nullable=False),
    sa.Column('bloqueio_pendente', sa.Boolean(), nullable=False),
    sa.Column('estacao_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['estacao_id'], ['estacao.id'], name=op.f('fk_bicicleta_estacao_id_estacao')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bicicleta')),
    sa.UniqueConstraint('qr_code', name=op.f('uq_bicicleta_qr_code'))
    )
    op.create_index(op.f('ix_bicicleta_estacao_id'), 'bicicleta', ['estacao_id'], unique=False)
    op.create_table('redistribuicao_frota',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('data_hora', sa.DateTime(timezone=True), nullable=False),
    sa.Column('operador_id', sa.Integer(), nullable=False),
    sa.Column('estacao_origem_id', sa.Integer(), nullable=False),
    sa.Column('estacao_destino_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['estacao_destino_id'], ['estacao.id'], name=op.f('fk_redistribuicao_frota_estacao_destino_id_estacao')),
    sa.ForeignKeyConstraint(['estacao_origem_id'], ['estacao.id'], name=op.f('fk_redistribuicao_frota_estacao_origem_id_estacao')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_redistribuicao_frota'))
    )
    op.create_table('redistribuicao_item',
    sa.Column('redistribuicao_id', sa.Integer(), nullable=False),
    sa.Column('bicicleta_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['bicicleta_id'], ['bicicleta.id'], name=op.f('fk_redistribuicao_item_bicicleta_id_bicicleta')),
    sa.ForeignKeyConstraint(['redistribuicao_id'], ['redistribuicao_frota.id'], name=op.f('fk_redistribuicao_item_redistribuicao_id_redistribuicao_frota')),
    sa.PrimaryKeyConstraint('redistribuicao_id', 'bicicleta_id', name=op.f('pk_redistribuicao_item'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('redistribuicao_item')
    op.drop_table('redistribuicao_frota')
    op.drop_index(op.f('ix_bicicleta_estacao_id'), table_name='bicicleta')
    op.drop_table('bicicleta')
    op.drop_table('evento_auditoria')
    op.drop_table('estacao')
