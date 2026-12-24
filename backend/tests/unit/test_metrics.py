"""REL-02 e REL-03: faturamento e taxa de no-show do mês."""

from decimal import Decimal

import pytest

from app.domain.metrics import StatusTotal, monthly_summary
from app.domain.status import AppointmentStatus

COMPLETED = AppointmentStatus.COMPLETED
NO_SHOW = AppointmentStatus.NO_SHOW
CONFIRMED = AppointmentStatus.CONFIRMED
CANCELED_BY_CLIENT = AppointmentStatus.CANCELED_BY_CLIENT
CANCELED_BY_SHOP = AppointmentStatus.CANCELED_BY_SHOP

# Fixture da spec: 10 concluídos de R$ 50 e 2 no-shows de R$ 50.
SPEC_MONTH = {
    COMPLETED: StatusTotal(count=10, price_cents=10 * 5000),
    NO_SHOW: StatusTotal(count=2, price_cents=2 * 5000),
}


@pytest.mark.req("REL-02")
def test_revenue_sums_completed() -> None:
    assert monthly_summary(SPEC_MONTH).revenue_cents == 50000  # R$ 500,00


@pytest.mark.req("REL-02")
def test_revenue_ignores_other_statuses() -> None:
    month = {
        COMPLETED: StatusTotal(count=1, price_cents=4590),
        CONFIRMED: StatusTotal(count=3, price_cents=15000),
        CANCELED_BY_CLIENT: StatusTotal(count=2, price_cents=10000),
        CANCELED_BY_SHOP: StatusTotal(count=1, price_cents=5000),
        NO_SHOW: StatusTotal(count=1, price_cents=5000),
    }

    assert monthly_summary(month).revenue_cents == 4590


@pytest.mark.req("REL-03")
def test_no_show_rate() -> None:
    # 2 / (10 + 2) = 0,1666… → 16,7%
    assert monthly_summary(SPEC_MONTH).no_show_rate == Decimal("0.167")


@pytest.mark.req("REL-03")
def test_no_show_rate_ignores_canceled_and_confirmed() -> None:
    month = {
        COMPLETED: StatusTotal(count=3, price_cents=15000),
        NO_SHOW: StatusTotal(count=1, price_cents=5000),
        CONFIRMED: StatusTotal(count=10, price_cents=50000),
        CANCELED_BY_CLIENT: StatusTotal(count=10, price_cents=50000),
    }

    assert monthly_summary(month).no_show_rate == Decimal("0.250")


@pytest.mark.req("REL-03")
def test_no_show_rate_rounds_half_up() -> None:
    # 1 / 8 = 0,125 exato; 1 / 16 = 0,0625 → 0,063 (não 0,062).
    one_in_eight = {COMPLETED: StatusTotal(7, 0), NO_SHOW: StatusTotal(1, 0)}
    one_in_sixteen = {COMPLETED: StatusTotal(15, 0), NO_SHOW: StatusTotal(1, 0)}

    assert monthly_summary(one_in_eight).no_show_rate == Decimal("0.125")
    assert monthly_summary(one_in_sixteen).no_show_rate == Decimal("0.063")


@pytest.mark.req("REL-03")
def test_month_without_appointments_has_zero_rate() -> None:
    summary = monthly_summary({})

    assert summary.no_show_rate == Decimal("0")
    assert summary.revenue_cents == 0


@pytest.mark.req("REL-03")
def test_month_with_only_canceled_has_zero_rate() -> None:
    summary = monthly_summary({CANCELED_BY_SHOP: StatusTotal(count=4, price_cents=20000)})

    assert summary.no_show_rate == Decimal("0")


@pytest.mark.req("REL-01")
def test_counts_cover_every_status() -> None:
    summary = monthly_summary(SPEC_MONTH)

    assert summary.counts == {
        CONFIRMED: 0,
        COMPLETED: 10,
        CANCELED_BY_CLIENT: 0,
        CANCELED_BY_SHOP: 0,
        NO_SHOW: 2,
    }
