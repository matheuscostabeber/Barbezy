"""TEN-02, TEN-07 e SRV-01: validação de barbearia, serviço e jornada."""

from datetime import time
from typing import Any

import pytest
from pydantic import ValidationError

from app.modules.catalog.schemas import (
    RESERVED_SLUGS,
    BarbershopCreate,
    ServiceCreate,
    WeeklySchedule,
    WorkingHoursRange,
)


def error_types(exc: ValidationError) -> set[tuple[str, str]]:
    return {(".".join(str(part) for part in error["loc"]), error["type"]) for error in exc.errors()}


def barbershop(**changes: Any) -> BarbershopCreate:
    data = {
        "name": "Barbearia do Zé",
        "slug": "barbearia-do-ze",
        "timezone": "America/Sao_Paulo",
        "accent_color": "#C8A04A",
    }
    return BarbershopCreate.model_validate(data | changes)


def service(**changes: Any) -> ServiceCreate:
    data = {"name": "Corte", "duration_min": 30, "price_cents": 5000, "category": "haircut"}
    return ServiceCreate.model_validate(data | changes)


# Barbearia (TEN-02)


@pytest.mark.parametrize("slug", ["abc", "barbearia-do-ze", "ze123", "a" * 40])
@pytest.mark.req("TEN-02")
def test_valid_slugs_are_accepted(slug: str) -> None:
    assert barbershop(slug=slug).slug == slug


@pytest.mark.parametrize(
    "slug",
    [
        "ab",
        "a" * 41,
        "Barbearia",
        "barbearia do ze",
        "barbearia_ze",
        "zé",
        "painel",
        "api",
        "admin",
    ],
    ids=["short", "long", "uppercase", "space", "underscore", "accent", "painel", "api", "admin"],
)
@pytest.mark.req("TEN-02")
def test_invalid_or_reserved_slug_is_unavailable(slug: str) -> None:
    with pytest.raises(ValidationError) as raised:
        barbershop(slug=slug)

    assert error_types(raised.value) == {("slug", "slug_unavailable")}


@pytest.mark.req("TEN-02")
def test_every_reserved_slug_is_rejected() -> None:
    for slug in RESERVED_SLUGS:
        with pytest.raises(ValidationError):
            barbershop(slug=slug)


@pytest.mark.req("TEN-02")
def test_reserved_slugs_include_the_site_routes() -> None:
    assert {"painel", "api", "admin", "entrar", "conta", "assets", "cancelar"} <= RESERVED_SLUGS


def test_timezone_must_be_iana() -> None:
    assert barbershop(timezone="America/Manaus").timezone == "America/Manaus"

    for invalid in ["Brasil/Sao_Paulo", "GMT-3x", "../etc/passwd", ""]:
        with pytest.raises(ValidationError) as raised:
            barbershop(timezone=invalid)
        assert error_types(raised.value) == {("timezone", "invalid_timezone")}


def test_timezone_defaults_to_sao_paulo() -> None:
    data = {"name": "Zé", "slug": "barbearia-do-ze", "accent_color": "#000000"}

    assert BarbershopCreate.model_validate(data).timezone == "America/Sao_Paulo"


@pytest.mark.parametrize("color", ["#C8A04A", "#000000", "#ffffff"])
def test_accent_color_accepts_hex(color: str) -> None:
    assert barbershop(accent_color=color).accent_color == color


@pytest.mark.parametrize("color", ["C8A04A", "#C8A04", "#C8A04AFF", "red", "#GGGGGG"])
def test_accent_color_rejects_other_formats(color: str) -> None:
    with pytest.raises(ValidationError) as raised:
        barbershop(accent_color=color)

    assert error_types(raised.value) == {("accent_color", "string_pattern_mismatch")}


def test_barbershop_name_is_required() -> None:
    with pytest.raises(ValidationError) as raised:
        barbershop(name="   ")

    assert error_types(raised.value) == {("name", "string_too_short")}


# Serviço (SRV-01)


@pytest.mark.req("SRV-01")
def test_service_validates_duration_price_category() -> None:
    valid = service(duration_min=45, price_cents=0, category="combo")
    assert (valid.duration_min, valid.price_cents, valid.category) == (45, 0, "combo")

    with pytest.raises(ValidationError) as raised:
        service(name="", duration_min=20, price_cents=-1, category="hair")

    assert error_types(raised.value) == {
        ("name", "string_too_short"),
        ("duration_min", "multiple_of"),
        ("price_cents", "greater_than_equal"),
        ("category", "literal_error"),
    }


@pytest.mark.parametrize("minutes", [15, 30, 60, 240])
@pytest.mark.req("SRV-01")
def test_service_duration_accepts_multiples_of_15_up_to_240(minutes: int) -> None:
    assert service(duration_min=minutes).duration_min == minutes


@pytest.mark.parametrize(
    ("minutes", "error"),
    [
        (0, "greater_than_equal"),
        (20, "multiple_of"),
        (255, "less_than_equal"),
        (-15, "greater_than_equal"),
    ],
)
@pytest.mark.req("SRV-01")
def test_service_duration_rejects_others(minutes: int, error: str) -> None:
    with pytest.raises(ValidationError) as raised:
        service(duration_min=minutes)

    assert ("duration_min", error) in error_types(raised.value)


@pytest.mark.parametrize("category", ["haircut", "beard", "combo", "other"])
@pytest.mark.req("SRV-01")
def test_service_categories(category: str) -> None:
    assert service(category=category).category == category


@pytest.mark.req("SRV-01")
def test_service_category_outside_list_is_rejected() -> None:
    with pytest.raises(ValidationError) as raised:
        service(category="Cabelo")

    assert error_types(raised.value) == {("category", "literal_error")}


# Jornada (TEN-07)


@pytest.mark.req("TEN-07")
def test_working_hours_range_must_end_after_start() -> None:
    with pytest.raises(ValidationError) as raised:
        WorkingHoursRange(weekday=0, start=time(12), end=time(9))

    assert error_types(raised.value) == {("", "end_before_start")}

    with pytest.raises(ValidationError):
        WorkingHoursRange(weekday=0, start=time(9), end=time(9))


@pytest.mark.parametrize("weekday", [-1, 7])
@pytest.mark.req("TEN-07")
def test_weekday_is_0_to_6(weekday: int) -> None:
    with pytest.raises(ValidationError):
        WorkingHoursRange(weekday=weekday, start=time(9), end=time(12))


@pytest.mark.req("TEN-07")
def test_weekly_schedule_rejects_overlapping_ranges() -> None:
    with pytest.raises(ValidationError) as raised:
        WeeklySchedule.model_validate(
            {
                "ranges": [
                    {"weekday": 1, "start": "09:00", "end": "12:00"},
                    {"weekday": 1, "start": "11:30", "end": "14:00"},
                ]
            }
        )

    assert error_types(raised.value) == {("ranges", "overlapping_ranges")}


@pytest.mark.req("TEN-07")
def test_weekly_schedule_accepts_touching_ranges_and_other_days() -> None:
    schedule = WeeklySchedule.model_validate(
        {
            "ranges": [
                {"weekday": 1, "start": "13:00", "end": "18:00"},
                {"weekday": 1, "start": "09:00", "end": "13:00"},
                {"weekday": 2, "start": "10:00", "end": "14:00"},
            ]
        }
    )

    assert len(schedule.ranges) == 3


@pytest.mark.parametrize(
    ("start", "end"),
    [("09:00Z", "12:00"), ("09:00", "12:00-03:00"), ("09:00Z", "12:00Z")],
)
@pytest.mark.req("TEN-07")
def test_working_hours_reject_times_with_timezone(start: str, end: str) -> None:
    # A jornada é relógio local da barbearia; fuso no horário seria ambíguo
    # (e misturar com e sem fuso quebrava a comparação com TypeError → 500).
    with pytest.raises(ValidationError) as raised:
        WorkingHoursRange.model_validate({"weekday": 0, "start": start, "end": end})

    assert {error_type for _, error_type in error_types(raised.value)} == {"time_with_timezone"}


@pytest.mark.parametrize("clock", ["09:00", "09:15", "09:30", "09:45"])
@pytest.mark.req("TEN-07")
def test_working_hours_accept_quarter_hours(clock: str) -> None:
    item = WorkingHoursRange.model_validate({"weekday": 0, "start": clock, "end": "18:00"})

    assert item.start.strftime("%H:%M") == clock


@pytest.mark.parametrize(
    ("start", "end"),
    [("09:10", "18:00"), ("09:00", "17:50"), ("09:00:30", "18:00"), ("09:00", "18:00:00.5")],
    ids=["start_10min", "end_50min", "seconds", "microseconds"],
)
@pytest.mark.req("TEN-07")
def test_working_hours_must_be_on_quarter_hours(start: str, end: str) -> None:
    # Jornada fora da grade de 15 min deixaria minutos sem uso no começo ou no fim.
    with pytest.raises(ValidationError) as raised:
        WorkingHoursRange.model_validate({"weekday": 0, "start": start, "end": end})

    assert {error_type for _, error_type in error_types(raised.value)} == {"not_quarter_hour"}
