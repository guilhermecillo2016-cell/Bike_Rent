"""
servicos_tecnicos/banco_de_dados/postgres/
--------------------------------------------
Implementação PostgreSQL da persistência ([A16]): conexão, pool, unidade de
trabalho, tabelas e (a partir da [A17]) os repositórios relacionais.

Só a camada técnica importa este pacote (e o SQLAlchemy). As classes de
domínio e os services conhecem apenas as interfaces de repositorios.py; a
fábrica escolhe esta implementação quando PERSISTENCIA=postgres.
"""
