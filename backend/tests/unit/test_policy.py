"""CAN-01, CAN-02, CAN-04 a CAN-07: prazos de cancelar, remarcar e no-show."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.policy import (
    Deadlines,
    can_client_cancel,
    can_mark_no_show,
    can_reschedule,
    deadlines,
)

START = datetime(2027, 3, 10, 15, 0, tzinfo=UTC)
WINDOW = timedelta(minutes=240)  # padrão da barbearia: 4 h
MINUTE = timedelta(minutes=1)
DAY = timedelta(hours=24)


@pytest.mark.parametrize(
    "before_start",
    [WINDOW, WINDOW + MINUTE, timedelta(days=3)],
    ids=["exact", "plus_1min", "3_days"],
)
@pytest.mark.req("CAN-04")
def test_reschedule_with_notice_greater_or_equal_window(before_start: timedelta) -> None:
    assert can_reschedule(now=START - before_start, start=START, window=WINDOW)


@pytest.mark.parametrize(
    "before_start",
    [WINDOW - MINUTE, MINUTE, timedelta(0), -MINUTE],
    ids=["minus_1min", "1min_before", "at_start", "after_start"],
)
@pytest.mark.req("CAN-05")
def test_reschedule_inside_window_is_refused(before_start: timedelta) -> None:
    assert not can_reschedule(now=START - before_start, start=START, window=WINDOW)


@pytest.mark.req("CAN-04", "CAN-05")
def test_reschedule_window_is_per_barbershop() -> None:
    # Com janela de 1 h, faltar 2 h basta; com a padrão de 4 h, não.
    two_hours_before = START - timedelta(hours=2)

    assert can_reschedule(now=two_hours_before, start=START, window=timedelta(hours=1))
    assert not can_reschedule(now=two_hours_before, start=START, window=WINDOW)


@pytest.mark.parametrize(
    "after_start",
    [timedelta(0), MINUTE, timedelta(hours=12), DAY],
    ids=["at_start", "1min_after", "12h_after", "exactly_24h"],
)
@pytest.mark.req("CAN-06")
def test_no_show_up_to_24h(after_start: timedelta) -> None:
    assert can_mark_no_show(now=START + after_start, start=START)


@pytest.mark.parametrize(
    "after_start",
    [-MINUTE, -timedelta(hours=3), DAY + MINUTE, timedelta(days=5)],
    ids=["1min_before", "3h_before", "24h_plus_1min", "5_days_after"],
)
@pytest.mark.req("CAN-07")
def test_no_show_before_start_or_after_24h_is_refused(after_start: timedelta) -> None:
    assert not can_mark_no_show(now=START + after_start, start=START)


@pytest.mark.parametrize(
    "before_start",
    [MINUTE, timedelta(minutes=30), timedelta(days=10)],
    ids=["1min_before", "30min_before", "10_days_before"],
)
@pytest.mark.req("CAN-01")
def test_client_cancels_before_start(before_start: timedelta) -> None:
    assert can_client_cancel(now=START - before_start, start=START)


@pytest.mark.parametrize(
    "after_start",
    [timedelta(0), MINUTE, timedelta(hours=2)],
    ids=["at_start", "1min_after", "2h_after"],
)
@pytest.mark.req("CAN-02")
def test_client_cannot_cancel_from_start_on(after_start: timedelta) -> None:
    assert not can_client_cancel(now=START + after_start, start=START)


@pytest.mark.req("CAN-01", "CAN-04")
def test_deadlines_for_the_api() -> None:
    assert deadlines(start=START, window=WINDOW) == Deadlines(
        cancelable_until=START,
        reschedulable_until=datetime(2027, 3, 10, 11, 0, tzinfo=UTC),
    )


@pytest.mark.req("CAN-01", "CAN-04")
def test_deadlines_agree_with_the_decisions() -> None:
    limits = deadlines(start=START, window=WINDOW)

    assert can_reschedule(now=limits.reschedulable_until, start=START, window=WINDOW)
    assert not can_reschedule(now=limits.reschedulable_until + MINUTE, start=START, window=WINDOW)
    assert can_client_cancel(now=limits.cancelable_until - MINUTE, start=START)
    assert not can_client_cancel(now=limits.cancelable_until, start=START)
