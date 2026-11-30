"""[B18] Contrato de RepositorioUsuario e RepositorioCartao."""

import pytest
from fastapi import HTTPException

from servicos_tecnicos.banco_de_dados.enums import PapelUsuario
from tests.contrato_repositorios import construir as c


# --- RepositorioUsuario ----------------------------------------------------------
def test_create_gera_id_e_busca_por_id_email_e_cpf(impl):
    ana = c.usuario(impl.repos)
    assert ana.id_usuario is not None
    repos = impl.recarregar()
    assert repos.usuario.get_by_id(ana.id_usuario).email == "ana@x.com"
    assert repos.usuario.get_by_email("ana@x.com").id_usuario == ana.id_usuario
    assert repos.usuario.get_by_cpf("52998224725").email == "ana@x.com"
    assert repos.usuario.get_by_email("ninguem@x.com") is None
    assert repos.usuario.get_by_cpf("") is None and repos.usuario.get_by_id(999) is None


def test_usuario_list_all_em_ordem_de_cadastro(impl):
    c.usuario(impl.repos, "ana@x.com", "52998224725")
    c.usuario(impl.repos, "bia@x.com", "11144477735")
    c.usuario(impl.repos, "op@x.com", None, PapelUsuario.OPERADOR_CAMPO)
    assert [u.email for u in impl.recarregar().usuario.list_all()] == ["ana@x.com", "bia@x.com", "op@x.com"]


def test_usuario_salvar_depois_de_alterar(impl):
    ana = c.usuario(impl.repos)
    ana.telefone = "48988887777"
    ana.endereco = "Rua Nova, 10"
    impl.repos.usuario.salvar(ana)
    recarregada = impl.recarregar().usuario.get_by_email("ana@x.com")
    assert (recarregada.telefone, recarregada.endereco) == ("48988887777", "Rua Nova, 10")
    assert recarregada.autenticar("123456")


def test_email_duplicado_e_recusado(impl):
    c.usuario(impl.repos, "ana@x.com", "52998224725")
    with pytest.raises(HTTPException) as erro:
        c.usuario(impl.repos, "ana@x.com", "11144477735")
    assert erro.value.status_code == 400


def test_cpf_duplicado_e_recusado(impl):
    c.usuario(impl.repos, "ana@x.com", "52998224725")
    with pytest.raises(HTTPException) as erro:
        c.usuario(impl.repos, "bia@x.com", "52998224725")
    assert erro.value.status_code == 400


def test_cpf_vazio_da_equipe_pode_repetir(impl):
    c.usuario(impl.repos, "adm@x.com", None, PapelUsuario.ADMINISTRADOR)
    c.usuario(impl.repos, "op@x.com", None, PapelUsuario.OPERADOR_CAMPO)
    assert len(impl.recarregar().usuario.list_all()) == 2


# --- RepositorioCartao (delegando para Usuario.cartoes) ---------------------------
def test_cartao_add_gera_id_e_entra_na_lista_do_usuario(impl):
    c.usuario(impl.repos)
    cartao = c.cartao(impl.repos)
    assert cartao.id_cartao is not None
    repos = impl.recarregar()
    assert [x.token for x in repos.usuario.get_by_email("ana@x.com").cartoes] == ["tok_1"]
    assert [x.token for x in repos.cartao.list_cartoes("ana@x.com")] == ["tok_1"]
    assert repos.cartao.get_cartao("ana@x.com", "tok_1").ultimos_digitos == "1111"


def test_cartao_credito_debito_e_remover(impl):
    c.usuario(impl.repos)
    c.cartao(impl.repos, token="tok_c", tipo="CARTAO_CREDITO")
    c.cartao(impl.repos, token="tok_d", tipo="CARTAO_DEBITO")
    repos = impl.recarregar()
    assert repos.cartao.get_credito_by_email("ana@x.com").token == "tok_c"
    assert repos.cartao.get_debito_by_email("ana@x.com").token == "tok_d"
    repos.cartao.remover_cartao("ana@x.com", repos.cartao.get_cartao("ana@x.com", "tok_c"))
    repos = impl.recarregar()
    assert repos.cartao.get_credito_by_email("ana@x.com") is None
    assert [x.token for x in repos.cartao.list_all()] == ["tok_d"]


def test_cartao_salvar_depois_de_alterar(impl):
    c.usuario(impl.repos)
    cartao = c.cartao(impl.repos)
    cartao.apelido = "trabalho"
    impl.repos.cartao.salvar(cartao)
    assert impl.recarregar().cartao.get_cartao("ana@x.com", "tok_1").apelido == "trabalho"


def test_cartao_de_outro_usuario_nao_aparece(impl):
    c.usuario(impl.repos, "ana@x.com", "52998224725")
    c.usuario(impl.repos, "bia@x.com", "11144477735")
    c.cartao(impl.repos, "ana@x.com")
    repos = impl.recarregar()
    assert repos.cartao.list_cartoes("bia@x.com") == []
    assert repos.cartao.get_cartao("bia@x.com", "tok_1") is None
