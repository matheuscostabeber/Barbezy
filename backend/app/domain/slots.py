"""Horários livres de um barbeiro em um dia (AGD-01, AGD-02).

Função pura: recebe a jornada do dia, bloqueios, agendamentos ocupantes e o
"agora", e devolve os inícios possíveis em UTC. Quem chama busca os dados no
banco e escolhe as faixas da jornada pelo dia da semana.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

GRID = timedelta(minutes=15)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class TimeRange:
    """Faixa da jornada no relógio local, como 09:00-12:00."""

    start: time
    end: time


@dataclass(frozen=True)
class Period:
    """Intervalo [start, end) com fuso, como um bloqueio ou um agendamento."""

    start: datetime
    end: datetime


def available_slots(
    *,
    day: date,
    working_hours: Sequence[TimeRange],
    blocks: Iterable[Period],
    busy: Iterable[Period],
    duration: timedelta,
    tz: ZoneInfo,
    now: datetime,
    min_notice: timedelta,
    max_advance_days: int,
) -> list[datetime]:
    """Inícios livres em `day` (data local da barbearia), em UTC e em ordem."""
    free = [
        Period(
            datetime.combine(day, shift.start, tzinfo=tz),
            datetime.combine(day, shift.end, tzinfo=tz),
        )
        for shift in working_hours
    ]
    for taken in [*blocks, *busy]:
        free = _subtract(free, taken)

    earliest = now + min_notice
    last_day = now.astimezone(tz).date() + timedelta(days=max_advance_days)
    # O último dia aberto vale inteiro: o limite é a meia-noite seguinte.
    latest_exclusive = datetime.combine(last_day + timedelta(days=1), time(0), tzinfo=tz)

    starts: list[datetime] = []
    for interval in sorted(free, key=lambda period: period.start):
        start = _ceil_to_grid(max(interval.start, earliest))
        while start + duration <= interval.end and start < latest_exclusive:
            starts.append(start.astimezone(UTC))
            start += GRID
    return starts


def _subtract(free: list[Period], taken: Period) -> list[Period]:
    """Tira `taken` de cada intervalo livre, partindo-o se for preciso."""
    remaining: list[Period] = []
    for interval in free:
        if taken.end <= interval.start or taken.start >= interval.end:
            remaining.append(interval)
            continue
        if interval.start < taken.start:
            remaining.append(Period(interval.start, taken.start))
        if taken.end < interval.end:
            remaining.append(Period(taken.end, interval.end))
    return remaining


def _ceil_to_grid(moment: datetime) -> datetime:
    """Arredonda para cima até o próximo :00, :15, :30 ou :45.

    A conta é feita em UTC. Todo fuso atual tem deslocamento múltiplo de
    15 min, então a grade em UTC é a mesma grade no relógio da barbearia.
    """
    remainder = (moment - _EPOCH) % GRID
    return moment if not remainder else moment + (GRID - remainder)
