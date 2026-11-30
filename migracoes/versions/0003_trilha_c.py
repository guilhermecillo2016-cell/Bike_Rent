"""Tabelas da trilha C ([C16]), como no Classes-bike-rent.pdf: USUARIO, CARTAO,
PACOTE_MINUTOS e PAGAMENTO.

Chave de USUARIO: ID substituto (INTEGER, identity), com e-mail e CPF únicos.
PAGAMENTO paga uma corrida OU um pacote (CHECK); a FK de LOCACAO_ID entra
com a tabela LOCACAO ([B19]). Tamanhos de texto de dominio/tamanhos.py.

Revision ID: 0003_trilha_c
Revises: 0002_trilha_a
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_trilha_c"
down_revision: Union[str, Sequence[str], None] = "0002_trilha_a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usuario",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("nome", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("cpf", sa.CHAR(length=11), nullable=True),
        sa.Column("telefone", sa.String(length=20), nullable=True),
        sa.Column("endereco", sa.String(length=200), nullable=True),
        sa.Column("senha_hash", sa.String(length=100), nullable=True),
        sa.Column("papel", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "papel IN ('CICLISTA', 'OPERADOR_CAMPO', 'ADMINISTRADOR')",
            name=op.f("ck_usuario_papel"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usuario")),
        sa.UniqueConstraint("cpf", name=op.f("uq_usuario_cpf")),
        sa.UniqueConstraint("email", name=op.f("uq_usuario_email")),
    )
    op.create_table(
        "cartao",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("ultimos_digitos", sa.CHAR(length=4), nullable=False),
        sa.Column("bandeira", sa.String(length=20), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("validade", sa.Date(), nullable=False),
        sa.Column("nome_titular", sa.String(length=120), nullable=False),
        sa.Column("apelido", sa.String(length=40), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], name=op.f("fk_cartao_usuario_id_usuario")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cartao")),
        sa.UniqueConstraint("token", name=op.f("uq_cartao_token")),
    )
    op.create_index(op.f("ix_cartao_usuario_id"), "cartao", ["usuario_id"], unique=False)
    op.create_table(
        "pacote_minutos",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("minutos_totais", sa.Integer(), nullable=False),
        sa.Column("minutos_restantes", sa.Integer(), nullable=False),
        sa.Column("data_validade", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], name=op.f("fk_pacote_minutos_usuario_id_usuario")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pacote_minutos")),
    )
    op.create_index(op.f("ix_pacote_minutos_usuario_id"), "pacote_minutos", ["usuario_id"], unique=False)
    op.create_table(
        "pagamento",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("valor", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("status", sa.String(length=15), nullable=False),
        sa.Column("token_cartao", sa.String(length=64), nullable=True),
        sa.Column("qr_code_pix", sa.Text(), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_hora", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locacao_id", sa.Integer(), nullable=True),
        sa.Column("pacote_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(locacao_id IS NULL) <> (pacote_id IS NULL)",
            name=op.f("ck_pagamento_corrida_ou_pacote"),
        ),
        sa.ForeignKeyConstraint(["pacote_id"], ["pacote_minutos.id"], name=op.f("fk_pagamento_pacote_id_pacote_minutos")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pagamento")),
    )
    op.create_index(op.f("ix_pagamento_locacao_id"), "pagamento", ["locacao_id"], unique=False)
    op.create_index(op.f("ix_pagamento_pacote_id"), "pagamento", ["pacote_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_pagamento_pacote_id"), table_name="pagamento")
    op.drop_index(op.f("ix_pagamento_locacao_id"), table_name="pagamento")
    op.drop_table("pagamento")
    op.drop_index(op.f("ix_pacote_minutos_usuario_id"), table_name="pacote_minutos")
    op.drop_table("pacote_minutos")
    op.drop_index(op.f("ix_cartao_usuario_id"), table_name="cartao")
    op.drop_table("cartao")
    op.drop_table("usuario")
