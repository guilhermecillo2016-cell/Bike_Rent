"""Monta dados de teste só pelas interfaces dos repositórios (serve para as
duas implementações)."""

from datetime import date, timedelta
from decimal import Decimal

from dominio.pagamento.cartao import Cartao
from dominio.tempo import agora
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario, TipoPagamento


def usuario(repos, email="ana@x.com", cpf="52998224725", papel=PapelUsuario.CICLISTA):
    u = Usuario(email.split("@")[0].title(), email, cpf, papel, telefone="48999999999")
    u.definir_senha("123456")
    return repos.usuario.create(u)


def cartao(repos, email="ana@x.com", token="tok_1", tipo="CARTAO_CREDITO", apelido="pessoal"):
    c = Cartao(token=token, ultimos_digitos="1111", bandeira="Visa", nome_titular="Ana",
               validade=date(2030, 12, 31), tipo=tipo, apelido=apelido)
    return repos.cartao.add_cartao(email, c)


def estacao(repos, nome="Centro", capacidade=10, lat=-27.6, lng=-48.5):
    return repos.estacao.create(nome, f"Rua {nome}", lat, lng, capacidade)


def corrida_encerrada(repos, u, bike, origem, destino, inicio_ha_min=30, minutos=10, valor="5.00"):
    loc = repos.locacao.create(u, bike, origem)
    loc.data_hora_inicio = agora() - timedelta(minutes=inicio_ha_min)
    loc.encerrar_locacao(destino, agora=loc.data_hora_inicio + timedelta(minutes=minutos))
    loc.valor_total = Decimal(valor)
    return repos.locacao.salvar(loc)


def pacote(repos, u, minutos=60, dias=7):
    return repos.pacote.create(u, minutos, agora() + timedelta(days=dias))


def pagamento_da_corrida(repos, loc, valor="5.00"):
    return repos.pagamento.create(Decimal(valor), TipoPagamento.CARTAO_CREDITO, locacao=loc,
                                  token_cartao="tok_1")
