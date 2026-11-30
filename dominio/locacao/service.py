"""
dominio/locacao/service.py
----------------------------
Regras de negócio do domínio Locacao: início da corrida (RF-07, RN-01,
RN-06, extensão 4-5a). O domínio depende só da interface da trava.
"""

from fastapi import HTTPException, status as http
from datetime import datetime
from typing import Optional


from dominio.bicicleta import service as bicicleta_service
from dominio.estacao import service as estacao_service
from dominio.usuario import service as usuario_service

from dominio.pagamento import service as pagamento_service
from dominio.pacote import service as pacote_service

from dominio.locacao.schemas import HistoricoCorrida, LocacaoPublic, LocacaoAndamento, LocacaoEncerrada

from dominio.avaria import service as avaria_service

from dominio.comprovante import service as comprovante_service

from servicos_tecnicos.banco_de_dados.fabrica import repositorios
from servicos_tecnicos.banco_de_dados.enums import StatusBicicleta, StatusEstacao, StatusPagamento
from dominio.locacao.locacao import Locacao
from dominio.tempo import agora as agora_utc, como_utc
from servicos_tecnicos.iot import ErroTrava, obter_trava


class EstacaoDestinoIndisponivel(Exception):
    """Destino bloqueada, em manutenção ou lotada. Carrega as estações
    autorizadas mais próximas com vaga (extensão 7a)."""

    def __init__(self, motivo: str, sugestoes: list):
        self.motivo = motivo
        self.sugestoes = sugestoes


def to_public(locacao: Locacao) -> LocacaoPublic:
    return LocacaoPublic(
        id=locacao.id,
        bicicleta_id=locacao.bicicleta_id,
        estacao_origem_id=locacao.estacao_origem_id,
        data_hora_inicio=locacao.data_hora_inicio,
        em_andamento=locacao.em_andamento,
    )


def to_historico(locacao: Locacao) -> HistoricoCorrida:
    pagamento = locacao.ultimo_pagamento()
    return HistoricoCorrida(
        locacao_id=locacao.id,
        data_hora_inicio=locacao.data_hora_inicio,
        data_hora_fim=locacao.data_hora_fim,
        em_andamento=locacao.em_andamento,
        estacao_origem_nome=locacao.estacao_origem.nome,
        estacao_destino_nome=locacao.estacao_destino.nome if locacao.estacao_destino else None,
        duracao_minutos=locacao.duracao_minutos,
        valor_total=locacao.valor_total,
        pagamento_status=pagamento.status if pagamento else None,
        cobranca_pendente=locacao.tem_cobranca_pendente(),
        comprovante_id=locacao.comprovante.id if locacao.comprovante else None,
    )


def listar_historico(usuario_email: str, limite: int = 20, deslocamento: int = 0) -> list[HistoricoCorrida]:
    """Corridas do ciclista, da mais recente para a mais antiga (HU 4, [B14])."""
    usuario = usuario_service.obter_usuario(usuario_email)
    return [to_historico(l) for l in repositorios().locacao.list_by_usuario(usuario, limite, deslocamento)]


SEM_CARTAO = "Cadastre um cartão de crédito para alugar uma bicicleta"
SO_DEBITO = (
    "Para alugar é preciso um cartão de crédito: o cartão de débito não vale "
    "para a corrida. Cadastre um cartão de crédito"
)


def _exigir_cartao_de_credito(usuario) -> None:
    """RN-06: só aluga quem tem cartão de crédito (quem decide é o Usuario,
    via PagamentoService.exigir_cartao_credito). 400 com a mensagem certa."""
    try:
        pagamento_service.exigir_cartao_credito(usuario.email)
    except HTTPException:
        raise HTTPException(
            status_code=http.HTTP_400_BAD_REQUEST,
            detail=SO_DEBITO if usuario.cartoes else SEM_CARTAO,
        )


def iniciar_locacao(usuario_email: str, qr_code: str) -> Locacao:
    """Inicia a corrida. Só cria a locação DEPOIS da trava confirmar.

    409 corrida já ativa / bicicleta sem estação ou estação inoperante;
    400 sem cartão de crédito (RN-06; quem só tem débito recebe a explicação);
    404 QR inexistente; BicicletaIndisponivel se inapta;
    503 se a trava não abriu (nada é alterado).
    """
    usuario = usuario_service.obter_usuario(usuario_email)

    if repositorios().locacao.get_ativa_by_usuario(usuario_email) is not None:
        raise HTTPException(
            status_code=http.HTTP_409_CONFLICT,
            detail="Você já tem uma corrida em andamento",
        )

    _exigir_cartao_de_credito(usuario)  # antes da trava e da locação (RN-06)

    bicicleta = bicicleta_service.validar_qr(qr_code)  # 404 / BicicletaIndisponivel

    if bicicleta.estacao_id is None:
        raise HTTPException(
            status_code=http.HTTP_409_CONFLICT,
            detail="A bicicleta não está em nenhuma estação",
        )
    estacao = bicicleta.estacao
    if estacao.status != StatusEstacao.OPERACIONAL:
        raise HTTPException(
            status_code=http.HTTP_409_CONFLICT,
            detail="A estação não está operacional",
        )

    # Extensão 4-5a: timeout ou falha -> cancela, nada muda.
    try:
        liberou = obter_trava().abrir(bicicleta.id)
    except ErroTrava:
        liberou = False
    if not liberou:
        raise HTTPException(
            status_code=http.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível destravar a bicicleta. Tente outra bicicleta.",
        )

    # Trava confirmada: agora sim a contagem começa (relógio do servidor).
    locacao = repositorios().locacao.create(usuario, bicicleta, estacao)
    estacao_service.remover_bicicleta(bicicleta.id)  # estacao_id = None
    bicicleta_service.iniciar_uso(bicicleta, usuario_email)  # DISPONIVEL -> EM_USO, auditado
    return locacao

def obter_locacao_ativa(user_email: str) -> Locacao:
    locacao = repositorios().locacao.get_ativa_by_usuario(user_email)
    if locacao is None:
        raise HTTPException(
            status_code=http.HTTP_404_NOT_FOUND,
            detail="Voce não tem nenhuma corrida em andamento"
        )
    return locacao

def calcular_andamento(locacao: Locacao, agora: Optional[datetime] = None) -> LocacaoAndamento:
    agora = como_utc(agora) or agora_utc()
    segundos = locacao.segundos_decorridos(agora)
    minutos = locacao.minutos_decorridos(agora)

    saldo = pacote_service.saldo_minutos(locacao.usuario_email)
    abatidos = locacao.abater_saldo_pacote(saldo, agora)
    custo = locacao.calcular_valor_trajeto(abatidos, agora)

    estacao = locacao.estacao_origem

    return LocacaoAndamento(
        locacao_id=locacao.id,
        bicicleta_id=locacao.bicicleta_id,
        estacao_origem_id=estacao.id,
        estacao_origem_nome=estacao.nome,
        data_hora_inicio=locacao.data_hora_inicio,
        duracao_segundos=segundos,
        duracao_minutos=minutos,
        minutos_pacote=abatidos,
        custo_estimado=custo,
    )


def encerrar_locacao(
    usuario_email: str,
    estacao_destino_id: int,
    agora: Optional[datetime] = None,
    descricao_avaria: Optional[str] = None
) -> LocacaoEncerrada:
    """Encerra a corrida (RF-09, RN-02, RN-05).

    404 sem corrida ativa ou destino inexistente; EstacaoDestinoIndisponivel
    (409 + sugestões) se o destino não recebe; 503 se o travamento não foi
    confirmado (a corrida continua ativa, nada muda).

    Falha na cobrança: DECISÃO — a locação fecha mesmo assim (a bicicleta já
    está travada). O pagamento fica RECUSADO/ausente e `cobranca_pendente`
    é True; a corrida nunca fica aberta por causa de cobrança.
    """
    locacao = obter_locacao_ativa(usuario_email)
    destino = estacao_service.obter_estacao(estacao_destino_id)

    # 1) Destino precisa receber a bicicleta (antes de mexer na trava)
    if destino.status != StatusEstacao.OPERACIONAL:
        raise EstacaoDestinoIndisponivel(
            "A estação de destino não está operacional",
            estacao_service.estacoes_proximas_com_vaga(destino),
        )
    if estacao_service.vagas_disponiveis(destino) <= 0:
        raise EstacaoDestinoIndisponivel(
            "A estação de destino está lotada",
            estacao_service.estacoes_proximas_com_vaga(destino),
        )

    # 2) Travamento físico (RN-02): sem confirmação, a corrida segue
    try:
        travou = obter_trava().confirmar_travamento(locacao.bicicleta_id, destino.id)
    except ErroTrava:
        travou = False
    if not travou:
        raise HTTPException(
            status_code=http.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Travamento não confirmado. Encaixe bem a bicicleta e tente novamente.",
        )

    # 3) Devolve a bicicleta (já validado: não falha)
    estacao_service.alocar_bicicleta(destino.id, locacao.bicicleta_id)
    bicicleta = bicicleta_service.finalizar_uso(  # DISPONIVEL ou EM_MANUTENCAO, auditado
        locacao.bicicleta_id, usuario_email
    )

    avaria_reportada = bool(descricao_avaria and descricao_avaria.strip())
    if avaria_reportada:
        avaria_service.reportar_avaria(usuario_email, bicicleta.id, descricao_avaria)

    # 4) Tarifa: abate o pacote e cobra só o excedente (RN-04/RN-05)
    fim = como_utc(agora) or agora_utc()
    segundos = locacao.segundos_decorridos(fim)
    minutos = locacao.minutos_decorridos(fim)
    abatidos = pacote_service.abater_minutos(usuario_email, minutos)

    # 5) Fecha a locação ANTES de cobrar
    locacao.encerrar_locacao(destino, abatidos, fim)
    repositorios().locacao.salvar(locacao)
    valor = locacao.valor_total

    # 6) Cobrança do excedente (extensão 9-10a: valor 0 -> sem cobrança)
    pagamento = None
    if valor > 0:
        try:
            pagamento = pagamento_service.PagamentoService().cobrar_corrida(
                usuario_email, valor, locacao.id
            )
        except HTTPException:
            pagamento = None  # ex.: sem cartão de crédito válido; corrida já está fechada

    pendente = valor > 0 and (pagamento is None or pagamento.status != StatusPagamento.APROVADO)

    comprovante = comprovante_service.emitir(locacao, pagamento)

    return LocacaoEncerrada(
        locacao_id=locacao.id,
        bicicleta_id=locacao.bicicleta_id,
        estacao_origem_id=locacao.estacao_origem_id,
        estacao_destino_id=destino.id,
        data_hora_inicio=locacao.data_hora_inicio,
        data_hora_fim=fim,
        duracao_segundos=segundos,
        duracao_minutos=minutos,
        minutos_pacote=abatidos,
        valor_total=valor,
        pagamento_status=pagamento.status if pagamento else None,
        cobranca_pendente=pendente,
        bicicleta_em_manutencao=bicicleta.status == StatusBicicleta.EM_MANUTENCAO,
        avaria_reportada=avaria_reportada,
        comprovante_id=comprovante.id
    )