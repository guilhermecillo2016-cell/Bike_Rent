"""
dominio/tempo.py
------------------
Data e hora do sistema ([A23], RNF-12). Todo momento criado pelo sistema
vem de `agora()`, com fuso UTC; no banco as colunas são TIMESTAMPTZ.

`como_utc` é usado na entrada: data/hora sem fuso (vinda da API ou de um
relógio injetado em teste) é interpretada como UTC.
"""

from datetime import datetime, timezone
from typing import Callable, Optional

UTC = timezone.utc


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
