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
    Boolean,
    Column,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    String,
    Table,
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

# RedistribuicaoFrota -> REDISTRIBUICAO_FROTA. OPERADOR_ID é FK para USUARIO
# no PDF; a restrição entra quando a tabela USUARIO existir ([C16]).
redistribuicao_frota = Table(
    "redistribuicao_frota",
    metadata,
    Column("id", Integer, Identity(), primary_key=True),
    Column("data_hora", TIMESTAMPTZ, nullable=False),
    Column("operador_id", Integer, nullable=False),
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
