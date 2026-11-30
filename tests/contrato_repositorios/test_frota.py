"""[B18] Contrato de RepositorioEstacao, RepositorioBicicleta,
RepositorioAuditoria e RepositorioRedistribuicao."""

from datetime import timedelta

from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota
from dominio.tempo import agora
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario, StatusBicicleta, StatusEstacao
from tests.contrato_repositorios import construir as c


# --- RepositorioEstacao ------------------------------------------------------------
def test_estacao_create_get_e_list_all(impl):
    a = c.estacao(impl.repos, "Centro")
    b = c.estacao(impl.repos, "Praia", lat=-27.5)
    repos = impl.recarregar()
    assert repos.estacao.get_by_id(a.id).nome == "Centro"
    assert (repos.estacao.get_by_id(b.id).latitude, repos.estacao.get_by_id(b.id).longitude) == (-27.5, -48.5)
    assert [e.nome for e in repos.estacao.list_all()] == ["Centro", "Praia"]
    assert repos.estacao.get_by_id(999) is None


def test_estacao_salvar_depois_de_alterar(impl):
    a = c.estacao(impl.repos)
    a.set_status(StatusEstacao.BLOQUEADA)
    impl.repos.estacao.salvar(a)
    assert impl.recarregar().estacao.get_by_id(a.id).status == StatusEstacao.BLOQUEADA


# --- RepositorioBicicleta ----------------------------------------------------------
def test_bicicleta_create_na_estacao_get_by_qr_e_list_by_estacao(impl):
    a, b = c.estacao(impl.repos, "A"), c.estacao(impl.repos, "B")
    b1, b2 = impl.repos.bicicleta.create(a), impl.repos.bicicleta.create(a)
    b3 = impl.repos.bicicleta.create(b)
    repos = impl.recarregar()
    assert [x.id for x in repos.bicicleta.list_by_estacao(a.id)] == [b1.id, b2.id]
    assert [x.id for x in repos.bicicleta.list_by_estacao(b.id)] == [b3.id]
    assert repos.bicicleta.get_by_qr(b1.qr_code).id == b1.id
    assert repos.bicicleta.get_by_qr("NAO-EXISTE") is None
    assert repos.estacao.get_by_id(a.id).vagas_disponiveis == 8
    assert [x.id for x in repos.bicicleta.list_all()] == [b1.id, b2.id, b3.id]


def test_bicicleta_salvar_status_e_reconstruir_o_estado(impl):
    a = c.estacao(impl.repos)
    bike = impl.repos.bicicleta.create(a)
    bike.set_status(StatusBicicleta.EM_MANUTENCAO)
    impl.repos.bicicleta.salvar(bike)
    recarregada = impl.recarregar().bicicleta.get_by_id(bike.id)
    assert recarregada.status == StatusBicicleta.EM_MANUTENCAO
    assert recarregada.apta_para_locacao() is False


def test_bicicleta_sem_estacao(impl):
    bike = impl.repos.bicicleta.create(None)
    assert impl.recarregar().bicicleta.get_by_id(bike.id).estacao is None


# --- RepositorioAuditoria ----------------------------------------------------------
def test_auditoria_create_gera_id_e_lista_em_ordem(impl):
    e1 = impl.repos.auditoria.create("op@x.com", "BICICLETA", 1, "DISPONIVEL", "BLOQUEADA")
    e2 = impl.repos.auditoria.create("op@x.com", "ESTACAO", 2, "OPERACIONAL", "BLOQUEADA")
    repos = impl.recarregar()
    assert [e.id for e in repos.auditoria.list_all()] == [e1.id, e2.id]
    evento = repos.auditoria.get_by_id(e1.id)
    assert (evento.tipo_entidade, evento.entidade_id, evento.status_novo) == ("BICICLETA", 1, "BLOQUEADA")
    assert evento.data_hora.utcoffset() == timedelta(0)


# --- RepositorioRedistribuicao -----------------------------------------------------
def test_redistribuicao_salvar_get_e_list_all(impl):
    op = c.usuario(impl.repos, "op@x.com", None, PapelUsuario.OPERADOR_CAMPO)
    a, b = c.estacao(impl.repos, "A"), c.estacao(impl.repos, "B")
    b1, b2 = impl.repos.bicicleta.create(a), impl.repos.bicicleta.create(a)
    r = RedistribuicaoFrota(op, a, b)
    r.adicionarBicicleta(b1)
    r.adicionarBicicleta(b2)
    r.executarTransferencia()
    for objeto, repo in ((a, impl.repos.estacao), (b, impl.repos.estacao),
                         (b1, impl.repos.bicicleta), (b2, impl.repos.bicicleta)):
        repo.salvar(objeto)
    impl.repos.redistribuicao.salvar(r)

    repos = impl.recarregar()
    [salva] = repos.redistribuicao.list_all()
    assert salva.id == r.id and salva.operador.email == "op@x.com"
    assert (salva.estacao_origem.id, salva.estacao_destino.id) == (a.id, b.id)
    assert sorted(x.id for x in salva.bicicletas) == sorted([b1.id, b2.id])
    assert repos.redistribuicao.get_by_id(r.id).data_hora is not None
    assert repos.redistribuicao.get_by_id(999) is None
    with repos.redistribuicao.transacao([a.id, b.id], [b1.id]):
        pass  # a transação existe nas duas implementações
