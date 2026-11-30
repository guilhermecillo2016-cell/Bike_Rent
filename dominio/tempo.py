"""
dominio/tempo.py
------------------
Data e hora do sistema ([A23], RNF-12). Todo momento criado pelo sistema
vem de `agora()`, com fuso UTC; no banco as colunas são TIMESTAMPTZ.

`como_utc` é usado na entrada: data/hora sem fuso (vinda da API ou de um
relógio injetado em teste) é interpretada como UTC.

Guardar é sempre em UTC. Quando a regra depende do dia ou da hora do
calendário de quem usa o sistema (hora de pico, dia de um filtro, mês de
validade do cartão), converte-se para FUSO_LOCAL (America/Sao_Paulo) com
`no_fuso_local` / `hoje_local`. No Windows o zoneinfo precisa do pacote tzdata.
"""

from datetime import date, datetime, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

UTC = timezone.utc
FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")


def agora() -> datetime:
    """Momento atual em UTC (único lugar que lê o relógio do sistema)."""
    return datetime.now(UTC)


def como_utc(momento: Optional[datetime]) -> Optional[datetime]:
    """Sem fuso -> o mesmo horário em UTC; com fuso -> convertido para UTC."""
    if momento is None:
        return None
    if momento.tzinfo is None:
        return momento.replace(tzinfo=UTC)
    return momento.astimezone(UTC)


def relogio_utc(relogio: Optional[Callable[[], datetime]] = None) -> Callable[[], datetime]:
    """Relógio injetável (testes) que sempre devolve UTC; padrão `agora`."""
    fonte = relogio or agora
    return lambda: como_utc(fonte())


def no_fuso_local(momento: datetime) -> datetime:
    """O mesmo instante no horário de Brasília (sem fuso = UTC)."""
    return como_utc(momento).astimezone(FUSO_LOCAL)


def hoje_local(momento: Optional[datetime] = None) -> date:
    """Dia do calendário de Brasília no instante dado (padrão: agora)."""
    return no_fuso_local(momento or agora()).date()
