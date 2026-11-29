from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "apresentacao" / "frontend"


def ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def test_tela_de_pacotes_oferece_credito_debito_e_pix():
    html = ler(FRONT / "index.html")
    assert 'id="pacote-metodo"' in html
    assert 'value="CARTAO_CREDITO"' in html
    assert 'value="CARTAO_DEBITO"' in html
    assert 'value="PIX"' in html
    assert 'id="pacote-metodo-aviso"' in html


def test_tela_pix_tem_qr_codigo_contagem_e_confirmacao_de_demonstracao():
    html = ler(FRONT / "index.html")
    js = ler(FRONT / "js" / "ciclista.js")
    for elemento in (
        'id="pix-qr"',
        'id="pix-valor"',
        'id="pix-contagem"',
        'id="pix-codigo"',
        'id="btn-pix-copiar"',
        'id="btn-pix-simular"',
    ):
        assert elemento in html
    assert 'api.post("/pix/confirmacao", { pagamento_id: pixAtual.pagamento_id })' in js
    assert 'api.get(`/webclient/pacotes/${pixAtual.pacote_id}/pagamento`)' in js
    assert "setTimeout(async () =>" in js


def test_tela_nao_promete_pix_para_uma_proxima_versao():
    html = ler(FRONT / "index.html").lower()
    assert "o pagamento por pix chega na próxima versão" not in html
    assert "por enquanto a compra é no cartão de crédito" not in html


def test_lista_de_pacotes_considera_os_quatro_status_de_pagamento():
    js = ler(FRONT / "js" / "ciclista.js")
    util = ler(FRONT / "js" / "util.js")
    for status in ("PENDENTE", "APROVADO", "RECUSADO", "CANCELADO"):
        assert f'"{status}"' in js
        assert f'{status}: ' in util


def test_frontend_gera_qr_code_sob_demanda():
    js = ler(FRONT / "js" / "ciclista.js")
    assert "async function carregarQrCodeGenerator()" in js
    assert "qrcode-generator/1.4.4/qrcode.min.js" in js
    assert "qr.createDataURL" in js
