"""Prazos de cancelar, remarcar e marcar no-show (CAN-01, CAN-02, CAN-04 a CAN-07).

Funções puras sobre horários: só respondem se o prazo permite. Se o status
permite é a máquina de estados (`status.py`) que decide; a API junta as duas e
responde 409 quando uma delas recusa (T34).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

NO_SHOW_LIMIT = timedelta(hours=24)


@dataclass(frozen=True)
class Deadlines:
    """Limites que a API devolve para a tela não recalcular a regra."""

    cancelable_until: datetime  # exclusivo: no início já não cancela
    reschedulable_until: datetime  # inclusivo: exatamente na janela ainda remarca


def deadlines(*, start: datetime, window: timedelta) -> Deadlines:
    return Deadlines(cancelable_until=start, reschedulable_until=start - window)


def can_client_cancel(*, now: datetime, start: datetime) -> bool:
    """Antes do início, a qualquer momento; do início em diante, não."""
    return now < start


def can_reschedule(*, now: datetime, start: datetime, window: timedelta) -> bool:
    """Só com antecedência maior ou igual à janela da barbearia."""
    return start - now >= window


def can_mark_no_show(*, now: datetime, start: datetime) -> bool:
    """Do início até 24 h depois, com os dois limites incluídos."""
    return start <= now <= start + NO_SHOW_LIMIT
