from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.comprovante import service as comprovante_service
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.locacao import service as locacao_service
from dominio.pagamento import service as pagamento_service
from dominio.pagamento.schemas import CartaoCreate
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import memoria, repository_pacote
from servicos_tecnicos.iot import definir_trava
from servicos_tecnicos.iot.mock import ModoTrava, TravaInteligenteMock
from dominio.tempo import agora

EMAIL = "c@x.com"
OUTRO = "outro@x.com"
NUMERO = "4111111111111111"


@pytest.fixture(autouse=True)
def _limpa():
    for d in (memoria.estacoes, memoria.bicicletas, memoria.locacoes,
              memoria.pacotes, memoria.pagamentos, memoria.comprovantes):
        d.clear()
    memoria.usuarios[EMAIL] = Usuario("Fulano", EMAIL)
    definir_trava(TravaInteligenteMock(ModoTrava.SUCESSO))
    yield
    definir_trava(None)
    memoria.usuarios.pop(EMAIL, None)


def _estacao(nome, lat=0.0):
    return estacao_service.criar_estacao(
        EstacaoCreate(nome=nome, endereco="Rua", latitude=lat, longitude=0, capacidade_total=10)
    )


def _encerrar(segundos=120, pacote_min=0):
    origem, destino = _estacao("Origem"), _estacao("Destino", 0.01)
    bike = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=origem.id))
    pagamento_service.vincular_cartao(
        EMAIL,
        CartaoCreate(numero_cartao=NUMERO, nome_titular="Fulano",
                     validade="12/99", cvv="123", tipo="credito"),
    )
    loc = locacao_service.iniciar_locacao(EMAIL, bike.qr_code)
    loc.data_hora_inicio = agora() - timedelta(seconds=segundos)
    if pacote_min:
        p = repository_pacote.create(memoria.usuarios[EMAIL], pacote_min, agora() + timedelta(days=7))
        p.ativo = True
    r = locacao_service.encerrar_locacao(EMAIL, destino.id)
    return loc, r


def test_comprovante_gerado_ao_encerrar():
    loc, r = _encerrar(120)
    c = comprovante_service.obter_do_ciclista(loc.id, EMAIL)
    assert r.comprovante_id == c.id
    assert c.trajeto == "Origem → Destino"
    assert c.duracao_minutos == 2
    assert c.tarifa_aplicada == loc.valor_total
    assert c.pago_com_pacote is False
    assert "final 1111" in c.metodo_pagamento


def test_pacote_cobriu_tudo_sem_pagamento():
    loc, _ = _encerrar(120, pacote_min=30)
    c = comprovante_service.obter_do_ciclista(loc.id, EMAIL)
    assert c.pago_com_pacote is True and c.pagamento_status is None
    assert c.metodo_pagamento == "Pago com pacote de minutos"
    assert c.minutos_pacote == 2


def test_pacote_parcial_mostra_pacote_e_cartao():
    loc, _ = _encerrar(8 * 60 - 30, pacote_min=5)
    c = comprovante_service.obter_do_ciclista(loc.id, EMAIL)
    assert c.metodo_pagamento.startswith("Pacote de minutos + ")
    assert "final 1111" in c.metodo_pagamento


def test_outro_ciclista_recebe_404():
    loc, _ = _encerrar()
    with pytest.raises(HTTPException) as e:
        comprovante_service.obter_do_ciclista(loc.id, OUTRO)
    assert e.value.status_code == 404


def test_locacao_inexistente_404():
    with pytest.raises(HTTPException) as e:
        comprovante_service.obter_do_ciclista(999, EMAIL)
    assert e.value.status_code == 404


CVV = "123"
CAMPOS_DE_CVV = ("cvv", "cvc", "codigo_seguranca", "codigo_de_seguranca")


def _vazamentos(dados, caminho=""):
    """Dados sensíveis de cartão no JSON do comprovante (RNF-09), olhando a
    estrutura e não o texto solto: (a) o número completo em algum valor,
    (b) um campo de CVV, (c) um valor de texto igual ao CVV. Campos de data
    (data_*) ficam de fora: os microssegundos podem conter "123" por acaso."""
    achados = []
    if isinstance(dados, dict):
        for chave, valor in dados.items():
            onde = f"{caminho}.{chave}" if caminho else chave
            if chave.lower() in CAMPOS_DE_CVV:
                achados.append(f"campo de CVV: {onde}")
            if chave.startswith("data_"):
                continue
            achados += _vazamentos(valor, onde)
    elif isinstance(dados, list):
        for i, item in enumerate(dados):
            achados += _vazamentos(item, f"{caminho}[{i}]")
    elif isinstance(dados, str):
        if NUMERO in "".join(c for c in dados if c.isdigit()):
            achados.append(f"número completo em {caminho}")
        if dados.strip() == CVV:
            achados.append(f"CVV em {caminho}")
    return achados


def test_nunca_expoe_numero_completo():
    loc, _ = _encerrar()
    corpo = comprovante_service.obter_do_ciclista(loc.id, EMAIL).model_dump(mode="json")
    assert _vazamentos(corpo) == []


@pytest.mark.parametrize(
    "vazado, esperado",
    [
        ({"metodo_pagamento": "Visa crédito", "cvv": "123"}, "campo de CVV: cvv"),
        ({"pagamento": {"CVC": "999"}}, "campo de CVV: pagamento.CVC"),
        ({"metodo_pagamento": "Visa 4111111111111111"}, "número completo em metodo_pagamento"),
        ({"metodo_pagamento": "Visa 4111 1111 1111 1111"}, "número completo em metodo_pagamento"),
        ({"extras": ["ok", "123"]}, "CVV em extras[1]"),
    ],
)
def test_a_verificacao_pega_o_vazamento(vazado, esperado):
    assert esperado in _vazamentos({"id": 1, "data_emissao": "2026-11-30T04:10:46.123022Z", **vazado})


def test_microssegundos_com_123_na_data_nao_sao_vazamento():
    assert _vazamentos({"data_emissao": "2026-11-30T04:10:46.123022Z",
                        "metodo_pagamento": "Visa crédito final 1111"}) == []

# --- [B21] ComprovanteViagem.gerar_extrato_formatado() (método do diagrama) ---------
def _comprovante_de(loc):
    return memoria.comprovantes[next(c for c, v in memoria.comprovantes.items() if v.locacao is loc)]


def test_extrato_com_pagamento_no_cartao():
    loc, _ = _encerrar(120)
    extrato = _comprovante_de(loc).gerar_extrato_formatado()
    assert isinstance(extrato, str)
    assert "Trajeto: Origem → Destino" in extrato
    assert "Duração: 2 min" in extrato and "Minutos do pacote usados: 0 min" in extrato
    valor = f"{loc.valor_total:.2f}".replace(".", ",")
    assert f"Tarifa aplicada: R$ {valor}" in extrato
    assert "Pagamento: Visa crédito final 1111" in extrato
    assert "Situação do pagamento: aprovado" in extrato
    assert NUMERO not in extrato


def test_extrato_sem_pagamento_quando_o_pacote_cobriu_tudo():
    loc, _ = _encerrar(120, pacote_min=30)
    extrato = _comprovante_de(loc).gerar_extrato_formatado()
    assert "Pagamento: Pago com pacote de minutos" in extrato
    assert "Tarifa aplicada: R$ 0,00" in extrato and "Minutos do pacote usados: 2 min" in extrato
    assert "Situação do pagamento" not in extrato


def test_extrato_com_cobranca_pendente_e_emissao_no_horario_de_brasilia(monkeypatch):
    from dominio.bicicleta.bicicleta import Bicicleta
    from dominio.comprovante.comprovante_viagem import ComprovanteViagem
    from dominio.estacao.estacao import Estacao
    from dominio.locacao.locacao import Locacao
    from dominio.tempo import UTC
    from servicos_tecnicos.banco_de_dados import fabrica

    # objetos montados à mão: o método não pode precisar de repositório
    def sem_repositorio():
        raise AssertionError("gerar_extrato_formatado não usa repositório")

    monkeypatch.setattr(fabrica, "repositorios", sem_repositorio)
    origem, destino = Estacao(1, "A", "Rua", 5), Estacao(2, "B", "Rua", 5)
    loc = Locacao(Usuario("Cid", "cid@x.com"), Bicicleta(1, "QR"), origem,
                  data_hora_inicio=datetime(2026, 11, 30, 15, 0, tzinfo=UTC))
    loc.encerrar_locacao(destino, agora=datetime(2026, 11, 30, 15, 4, 30, tzinfo=UTC))
    comprovante = ComprovanteViagem(loc, None, id_comprovante=7)
    comprovante.data_emissao = datetime(2026, 11, 30, 15, 5, tzinfo=UTC)  # 12:05 em Brasília

    extrato = comprovante.gerar_extrato_formatado()
    assert extrato.splitlines()[0] == "BIKE RENT - COMPROVANTE DE VIAGEM Nº 7"
    assert "Emitido em: 30/11/2026 12:05 (horário de Brasília)" in extrato
    assert "Trajeto: A → B" in extrato and "Duração: 5 min" in extrato
    assert "Pagamento: Cobrança pendente" in extrato


def test_reais_com_milhar():
    from decimal import Decimal

    from dominio.comprovante.comprovante_viagem import _reais

    assert _reais(Decimal("1234.5")) == "R$ 1.234,50"
    assert _reais(Decimal("3")) == "R$ 3,00"


def test_json_do_comprovante_nao_muda():
    loc, _ = _encerrar(120)
    corpo = comprovante_service.obter_do_ciclista(loc.id, EMAIL).model_dump()
    assert set(corpo) == {"id", "locacao_id", "data_emissao", "trajeto", "data_hora_inicio",
                          "data_hora_fim", "duracao_minutos", "minutos_pacote", "tarifa_aplicada",
                          "metodo_pagamento", "pago_com_pacote", "pagamento_status"}
