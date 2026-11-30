"""
servicos_tecnicos/banco_de_dados/postgres/tabelas.py
------------------------------------------------------
Tabelas do mapeamento OO-relacional (docs/iteracao-3/Classes-bike-rent.pdf).
O Alembic compara as migrações com este `metadata`. Tamanhos de texto vêm de
dominio/tamanhos.py ([A24]), os mesmos que a API valida.

Cada trilha acrescenta as tabelas das suas classes ([A17], [B19], [C16]).
Listas derivadas do diagrama (com "/") não viram coluna nem tabela ([A21]).
"""

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Column,
    Index,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
)

from dominio import tamanhos

# Nomes previsíveis para chaves e índices (as migrações dependem deles).
metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

TIMESTAMPTZ = DateTime(timezone=True)

# --- Trilha A ([A17]) --------------------------------------------------------
# Estacao e Geolocalizacao -> ESTACAO (Geolocalizacao vira latitude/longitude)
estacao = Table(
    "estacao",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("nome", String(tamanhos.ESTACAO_NOME), nullable=False),
    Column("endereco", String(tamanhos.ESTACAO_ENDERECO), nullable=False),
    Column("capacidade_total", Integer, nullable=False),
    Column("status", String(tamanhos.ESTACAO_STATUS), nullable=False),
    Column("latitude", Double, nullable=True),
    Column("longitude", Double, nullable=True),
)

# Bicicleta -> BICICLETA. ESTACAO_ID é o lado N da lista Estacao.bicicletas
# (nulo enquanto a bicicleta está em corrida). STATUS guarda o StatusBicicleta;
# o objeto de estado (padrão State) é reconstruído a partir dele.
bicicleta = Table(
    "bicicleta",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("qr_code", String(tamanhos.BICICLETA_QR_CODE), nullable=False, unique=True),
    Column("status", String(tamanhos.BICICLETA_STATUS), nullable=False),
    Column("bloqueio_pendente", Boolean, nullable=False),
    Column("estacao_id", Integer, ForeignKey("estacao.id"), nullable=True, index=True),
)

# EventoAuditoria -> EVENTO_AUDITORIA (ENTIDADE_ID aponta para bicicleta ou
# estação conforme TIPO_ENTIDADE, por isso não é chave estrangeira)
evento_auditoria = Table(
    "evento_auditoria",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("data_hora", TIMESTAMPTZ, nullable=False),
    Column("usuario_email", String(tamanhos.AUDITORIA_USUARIO_EMAIL), nullable=False),
    Column("tipo_entidade", String(tamanhos.AUDITORIA_TIPO_ENTIDADE), nullable=False),
    Column("entidade_id", Integer, nullable=False),
    Column("status_anterior", String(tamanhos.AUDITORIA_STATUS), nullable=False),
    Column("status_novo", String(tamanhos.AUDITORIA_STATUS), nullable=False),
)

# --- Trilha C ([C16]) --------------------------------------------------------
# Usuario -> USUARIO. Chave substituta ID (como no PDF); e-mail e CPF únicos
# (CPF nulo para administrador e operador). As listas /locacoes,
# /reportes_avaria e /redistribuicoes são derivadas: não viram coluna.
usuario = Table(
    "usuario",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("nome", String(tamanhos.USUARIO_NOME), nullable=False),
    Column("email", String(tamanhos.USUARIO_EMAIL), nullable=False, unique=True),
    Column("cpf", CHAR(tamanhos.USUARIO_CPF), nullable=True, unique=True),
    Column("telefone", String(tamanhos.USUARIO_TELEFONE), nullable=True),
    Column("endereco", String(tamanhos.USUARIO_ENDERECO), nullable=True),
    Column("senha_hash", String(tamanhos.USUARIO_SENHA_HASH), nullable=True),
    Column("papel", String(tamanhos.USUARIO_PAPEL), nullable=False),
    CheckConstraint("papel IN ('CICLISTA', 'OPERADOR_CAMPO', 'ADMINISTRADOR')", name="papel"),
)

# Cartao -> CARTAO (lista guardada Usuario.cartoes: FK no lado N). Só dados
# tokenizados: nenhum número completo nem CVV (RNF-09).
cartao = Table(
    "cartao",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("token", String(tamanhos.CARTAO_TOKEN), nullable=False, unique=True),
    Column("ultimos_digitos", CHAR(tamanhos.CARTAO_ULTIMOS_DIGITOS), nullable=False),
    Column("bandeira", String(tamanhos.CARTAO_BANDEIRA), nullable=False),
    Column("tipo", String(tamanhos.CARTAO_TIPO), nullable=False),
    Column("validade", Date, nullable=False),
    Column("nome_titular", String(tamanhos.CARTAO_NOME_TITULAR), nullable=False),
    Column("apelido", String(tamanhos.CARTAO_APELIDO), nullable=True),
    Column("usuario_id", Integer, ForeignKey("usuario.id"), nullable=False, index=True),
)

# PacoteMinutos -> PACOTE_MINUTOS (lista guardada Usuario.pacotes)
pacote_minutos = Table(
    "pacote_minutos",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("minutos_totais", Integer, nullable=False),
    Column("minutos_restantes", Integer, nullable=False),
    Column("data_validade", TIMESTAMPTZ, nullable=False),
    Column("ativo", Boolean, nullable=False),
    Column("usuario_id", Integer, ForeignKey("usuario.id"), nullable=False, index=True),
)

# Pagamento -> PAGAMENTO (listas guardadas Locacao.pagamentos e
# PacoteMinutos.pagamentos). Paga uma corrida OU um pacote; LOCACAO_ID -> LOCACAO
# desde a revisão 0005 ([B19]).
pagamento = Table(
    "pagamento",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("valor", Numeric(10, 2), nullable=False),
    Column("tipo", String(tamanhos.PAGAMENTO_TIPO), nullable=False),
    Column("status", String(tamanhos.PAGAMENTO_STATUS), nullable=False),
    Column("token_cartao", String(tamanhos.PAGAMENTO_TOKEN_CARTAO), nullable=True),
    Column("qr_code_pix", Text, nullable=True),
    Column("expira_em", TIMESTAMPTZ, nullable=True),
    Column("data_hora", TIMESTAMPTZ, nullable=False),
    Column("locacao_id", Integer, ForeignKey("locacao.id"), nullable=True, index=True),
    Column("pacote_id", Integer, ForeignKey("pacote_minutos.id"), nullable=True, index=True),
    CheckConstraint("(locacao_id IS NULL) <> (pacote_id IS NULL)", name="corrida_ou_pacote"),
)

# RedistribuicaoFrota -> REDISTRIBUICAO_FROTA (OPERADOR_ID -> USUARIO desde a
# revisão 0004).
redistribuicao_frota = Table(
    "redistribuicao_frota",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("data_hora", TIMESTAMPTZ, nullable=False),
    Column("operador_id", Integer, ForeignKey("usuario.id"), nullable=False),
    Column("estacao_origem_id", Integer, ForeignKey("estacao.id"), nullable=False),
    Column("estacao_destino_id", Integer, ForeignKey("estacao.id"), nullable=False),
)

# Tabela de associação REDISTRIBUICAO_ITEM (sem classe): lista guardada
# RedistribuicaoFrota.bicicletas; PK composta pelas duas FKs.
redistribuicao_item = Table(
    "redistribuicao_item",
    metadata,
    Column("redistribuicao_id", Integer, ForeignKey("redistribuicao_frota.id"), primary_key=True),
    Column("bicicleta_id", Integer, ForeignKey("bicicleta.id"), primary_key=True),
)


# --- Trilha B ([B19]) --------------------------------------------------------
# Locacao -> LOCACAO. /em_andamento é derivado (DATA_HORA_FIM nulo): não vira
# coluna. ESTACAO_DESTINO_ID nulo enquanto a corrida não termina.
locacao = Table(
    "locacao",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("data_hora_inicio", TIMESTAMPTZ, nullable=False, index=True),
    Column("data_hora_fim", TIMESTAMPTZ, nullable=True),
    Column("minutos_pacote", Integer, nullable=False),
    Column("valor_total", Numeric(10, 2), nullable=True),
    Column("duracao_minutos", Integer, nullable=True),
    Column("usuario_id", Integer, ForeignKey("usuario.id"), nullable=False, index=True),
    Column("bicicleta_id", Integer, ForeignKey("bicicleta.id"), nullable=False, index=True),
    Column("estacao_origem_id", Integer, ForeignKey("estacao.id"), nullable=False, index=True),
    Column("estacao_destino_id", Integer, ForeignKey("estacao.id"), nullable=True, index=True),
)
# corrida ativa do usuário (uma por vez): índice só das que não terminaram
Index(
    "ix_locacao_ativa_por_usuario", locacao.c.usuario_id,
    postgresql_where=locacao.c.data_hora_fim.is_(None),
)

# Consultas agregadas do relatório ([A19])
Index("ix_locacao_periodo_estacao", locacao.c.data_hora_inicio, locacao.c.estacao_origem_id)
Index("ix_pagamento_data_hora", pagamento.c.data_hora)

# ComprovanteViagem -> COMPROVANTE_VIAGEM (Locacao.comprovante: um por
# locação, FK única; Pagamento.comprovantes: FK opcional)
comprovante_viagem = Table(
    "comprovante_viagem",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("data_emissao", TIMESTAMPTZ, nullable=False),
    Column("resumo_trajeto", Text, nullable=False),
    Column("tarifa_aplicada", Numeric(10, 2), nullable=False),
    Column("locacao_id", Integer, ForeignKey("locacao.id"), nullable=False, unique=True),
    Column("pagamento_id", Integer, ForeignKey("pagamento.id"), nullable=True, index=True),
)

# ReporteAvaria -> REPORTE_AVARIA
reporte_avaria = Table(
    "reporte_avaria",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("descricao", String(tamanhos.AVARIA_DESCRICAO), nullable=False),
    Column("data_hora", TIMESTAMPTZ, nullable=False),
    Column("status", String(tamanhos.AVARIA_STATUS), nullable=False),
    Column("bicicleta_id", Integer, ForeignKey("bicicleta.id"), nullable=False, index=True),
    Column("usuario_id", Integer, ForeignKey("usuario.id"), nullable=False, index=True),
)
