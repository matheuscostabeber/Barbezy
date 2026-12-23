"""Métricas do resumo mensal (REL-02, REL-03).

Recebe os totais já agregados pelo banco (quantidade e soma dos preços
congelados por status), para não trazer cada agendamento do mês para o Python.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.domain.status import AppointmentStatus

RATE_PRECISION = Decimal("0.001")  # 16,7% vira 0.167


@dataclass(frozen=True)
class StatusTotal:
    count: int
    price_cents: int  # soma dos preços congelados, em centavos


@dataclass(frozen=True)
class MonthlySummary:
    counts: dict[AppointmentStatus, int]
    revenue_cents: int
    no_show_rate: Decimal  # fração entre 0 e 1, com 3 casas


def monthly_summary(totals: Mapping[AppointmentStatus, StatusTotal]) -> MonthlySummary:
    empty = StatusTotal(count=0, price_cents=0)
    completed = totals.get(AppointmentStatus.COMPLETED, empty)
    no_show = totals.get(AppointmentStatus.NO_SHOW, empty)

    return MonthlySummary(
        counts={status: totals.get(status, empty).count for status in AppointmentStatus},
        revenue_cents=completed.price_cents,
        no_show_rate=_rate(no_show.count, completed.count + no_show.count),
    )


def _rate(part: int, whole: int) -> Decimal:
    """part / whole com 3 casas, arredondando 0,0625 para 0,063; 0 se whole é 0."""
    if whole == 0:
        return Decimal(0)
    return (Decimal(part) / Decimal(whole)).quantize(RATE_PRECISION, rounding=ROUND_HALF_UP)
