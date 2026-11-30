"""
servicos_tecnicos/banco_de_dados/postgres/tabelas.py
------------------------------------------------------
Tabelas do mapeamento OO-relacional (docs/iteracao-3/Classes-bike-rent.pdf).
O Alembic compara as migrações com este `metadata`.

Cada trilha acrescenta as tabelas das suas classes ([A17], [B19], [C16]).
"""

from sqlalchemy import MetaData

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
