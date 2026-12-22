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
    """Inícios livres em `day` (data local da barbearia), em UTC e em ordem.

    As contas são feitas em UTC. Entre horários do mesmo fuso, o Python soma e
    compara pelo relógio de parede, o que erra em dia de horário de verão.
    """
    free = [
        Period(_to_utc(day, shift.start, tz), _to_utc(day, shift.end, tz))
        for shift in working_hours
    ]
    for taken in [*blocks, *busy]:
        free = _subtract(free, Period(taken.start.astimezone(UTC), taken.end.astimezone(UTC)))

    earliest = (now + min_notice).astimezone(UTC)
    last_day = now.astimezone(tz).date() + timedelta(days=max_advance_days)
    # O último dia aberto vale inteiro: o limite é a meia-noite seguinte.
    latest_exclusive = _to_utc(last_day + timedelta(days=1), time(0), tz)

    starts: list[datetime] = []
    for interval in sorted(free, key=lambda period: period.start):
        start = _ceil_to_grid(max(interval.start, earliest))
        while start + duration <= interval.end and start < latest_exclusive:
            starts.append(start)
            start += GRID
    return starts


def _to_utc(day: date, clock: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, clock, tzinfo=tz).astimezone(UTC)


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
