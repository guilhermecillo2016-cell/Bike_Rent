"""
servicos_tecnicos/banco_de_dados/postgres/repositorios.py
-----------------------------------------------------------
Repositórios PostgreSQL disponíveis, por campo da fábrica (`Repositorios`).
Os campos que ainda não têm implementação relacional continuam em memória;
cada trilha acrescenta os seus ([A17], [B19], [C16]).
"""

from servicos_tecnicos.banco_de_dados.consultas_memoria import ConsultasMemoria
from servicos_tecnicos.banco_de_dados.postgres.consultas import ConsultasPostgres
from servicos_tecnicos.banco_de_dados.postgres.repositorio_auditoria import (
    RepositorioAuditoriaPostgres,
)
from servicos_tecnicos.banco_de_dados.postgres.repositorio_redistribuicao import (
    RepositorioRedistribuicaoPostgres,
)
from servicos_tecnicos.banco_de_dados.postgres.repositorios_frota import (
    MapaDeIdentidade,
    RepositorioBicicletaPostgres,
    RepositorioEstacaoPostgres,
)
from servicos_tecnicos.banco_de_dados.postgres.repositorios_usuario import (
    CarregadorDeUsuarios,
    RepositorioCartaoPostgres,
    RepositorioPacotePostgres,
    RepositorioPagamentoPostgres,
    RepositorioUsuarioPostgres,
)


def implementacoes() -> dict:
    """Trilha A ([A17]) e trilha C ([C16]), compartilhando um mapa de
    identidade; e as consultas dos atributos derivados ([A21]) que já leem
    tabelas do banco."""
    mapa = MapaDeIdentidade()
    carregador = CarregadorDeUsuarios(mapa)
    usuario = RepositorioUsuarioPostgres(carregador)
    pacote = RepositorioPacotePostgres(carregador, usuario)
    redistribuicao = RepositorioRedistribuicaoPostgres(mapa)
    return {
        "estacao": RepositorioEstacaoPostgres(mapa),
        "bicicleta": RepositorioBicicletaPostgres(mapa),
        "auditoria": RepositorioAuditoriaPostgres(),
        "redistribuicao": redistribuicao,
        "usuario": usuario,
        "cartao": RepositorioCartaoPostgres(usuario),
        "pacote": pacote,
        "pagamento": RepositorioPagamentoPostgres(carregador, pacote),
        "consultas": ConsultasPostgres(redistribuicao, ConsultasMemoria()),
    }
