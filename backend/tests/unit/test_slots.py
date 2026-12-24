"""AGD-01 e AGD-02: horários livres de um barbeiro em um dia."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.slots import Period, TimeRange, available_slots

pytestmark = pytest.mark.req("AGD-01")

SAO_PAULO = ZoneInfo("America/Sao_Paulo")  # UTC-3, sem horário de verão
TOKYO = ZoneInfo("Asia/Tokyo")  # UTC+9
DAY = date(2027, 3, 10)
LONG_BEFORE = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)


def local(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=SAO_PAULO)


def local_period(start: tuple[int, int], end: tuple[int, int]) -> Period:
    return Period(local(*start), local(*end))


def as_local_times(slots: list[datetime], tz: ZoneInfo = SAO_PAULO) -> list[str]:
    return [slot.astimezone(tz).strftime("%Y-%m-%d %H:%M") for slot in slots]


def every_15(start: datetime, last: datetime) -> list[str]:
    times = []
    while start <= last:
        times.append(start.strftime("%Y-%m-%d %H:%M"))
        start += timedelta(minutes=15)
    return times


def slots(
    working_hours: list[TimeRange],
    duration_min: int,
    *,
    blocks: list[Period] | None = None,
    busy: list[Period] | None = None,
    day: date = DAY,
    tz: ZoneInfo = SAO_PAULO,
    now: datetime = LONG_BEFORE,
) -> list[datetime]:
    return available_slots(
        day=day,
        working_hours=working_hours,
        blocks=blocks or [],
        busy=busy or [],
        duration=timedelta(minutes=duration_min),
        tz=tz,
        now=now,
        min_notice=timedelta(minutes=120),
        max_advance_days=30,
    )


def test_slots_are_shift_minus_blocks_and_busy_on_15_min_grid() -> None:
    # Livre: 09:00-09:20, 09:40-10:15 e 10:30-11:00. 09:40 não está na grade.
    result = slots(
        [TimeRange(time(9), time(11))],
        30,
        blocks=[local_period((9, 20), (9, 40))],
        busy=[local_period((10, 15), (10, 30))],
    )

    assert as_local_times(result) == ["2027-03-10 09:45", "2027-03-10 10:30"]


def test_slots_are_returned_in_utc() -> None:
    result = slots([TimeRange(time(9), time(9, 30))], 30)

    assert result == [datetime(2027, 3, 10, 12, 0, tzinfo=UTC)]
    assert result[0].utcoffset() == timedelta(0)


def test_lunch_break_has_no_slots() -> None:
    result = slots([TimeRange(time(9), time(12)), TimeRange(time(13), time(15))], 60)

    assert as_local_times(result) == every_15(local(9), local(11)) + every_15(local(13), local(14))


def test_service_longer_than_rest_of_shift_is_not_offered() -> None:
    result = slots([TimeRange(time(9), time(10))], 45)

    assert as_local_times(result) == ["2027-03-10 09:00", "2027-03-10 09:15"]


def test_service_longer_than_whole_shift_has_no_slots() -> None:
    assert slots([TimeRange(time(9), time(10))], 75) == []


def test_slot_is_not_split_across_a_block() -> None:
    # 60 min cabem antes e depois do bloqueio, mas nunca atravessando ele.
    result = slots(
        [TimeRange(time(9), time(12))],
        60,
        blocks=[local_period((10, 0), (11, 0))],
    )

    assert as_local_times(result) == ["2027-03-10 09:00", "2027-03-10 11:00"]


def test_block_covering_the_whole_day_leaves_no_slots() -> None:
    whole_day = Period(local(0), local(0, day=DAY + timedelta(days=1)))

    assert slots([TimeRange(time(9), time(18))], 30, blocks=[whole_day]) == []


def test_late_evening_slot_belongs_to_the_local_day() -> None:
    # 23:00 em São Paulo já é dia 11 em UTC, mas é um horário do dia 10.
    result = slots([TimeRange(time(22, 30), time(23, 30))], 30)

    assert as_local_times(result) == ["2027-03-10 22:30", "2027-03-10 22:45", "2027-03-10 23:00"]
    assert result[-1] == datetime(2027, 3, 11, 2, 0, tzinfo=UTC)


def test_early_morning_in_tokyo_is_previous_day_in_utc() -> None:
    result = slots([TimeRange(time(8), time(9))], 30, tz=TOKYO)

    assert as_local_times(result, TOKYO) == [
        "2027-03-10 08:00",
        "2027-03-10 08:15",
        "2027-03-10 08:30",
    ]
    assert result[0] == datetime(2027, 3, 9, 23, 0, tzinfo=UTC)


@pytest.mark.req("AGD-02")
def test_slots_respect_min_and_max_notice() -> None:
    hours = [TimeRange(time(9), time(13))]

    # Mínima de 2 h: agora 09:10 → nada antes de 11:10, e a grade leva a 11:15.
    same_day = slots(hours, 30, now=local(9, 10))
    assert as_local_times(same_day) == every_15(local(11, 15), local(12, 30))

    # Exatamente agora + 2 h ainda vale.
    assert as_local_times(slots(hours, 30, now=local(9)))[0] == "2027-03-10 11:00"

    # Máxima de 30 dias: hoje é 01/03, então 31/03 ainda abre e 01/04 não.
    now = local(10, day=date(2027, 3, 1))
    last_day = date(2027, 3, 31)
    assert as_local_times(slots(hours, 30, now=now, day=last_day))[-1] == "2027-03-31 12:30"
    assert slots(hours, 30, now=now, day=last_day + timedelta(days=1)) == []


@pytest.mark.req("AGD-02")
def test_max_notice_uses_the_barbershop_calendar_day() -> None:
    # 01/03 23:30 em São Paulo já é 02/03 em UTC; o "hoje" é o da barbearia.
    now = local(23, 30, day=date(2027, 3, 1))

    assert slots([TimeRange(time(9), time(10))], 30, now=now, day=date(2027, 3, 31)) != []
    assert slots([TimeRange(time(9), time(10))], 30, now=now, day=date(2027, 4, 1)) == []


@pytest.mark.req("AGD-02")
def test_past_day_has_no_slots() -> None:
    assert (
        slots([TimeRange(time(9), time(18))], 30, now=local(9, day=DAY + timedelta(days=1))) == []
    )


def test_shift_on_a_daylight_saving_day_counts_real_minutes() -> None:
    # Em Nova York, 07/11/2027 tem 01:00-02:00 duas vezes: 00:00-03:00 dura 4 h.
    new_york = ZoneInfo("America/New_York")
    result = slots(
        [TimeRange(time(0), time(3))],
        30,
        day=date(2027, 11, 7),
        tz=new_york,
        now=datetime(2027, 11, 1, tzinfo=UTC),
    )

    assert result[0] == datetime(2027, 11, 7, 4, 0, tzinfo=UTC)
    assert result[-1] == datetime(2027, 11, 7, 7, 30, tzinfo=UTC)
    assert len(result) == 15
