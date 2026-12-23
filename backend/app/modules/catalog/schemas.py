"""Schemas de entrada do catálogo (TEN-02, TEN-07, SRV-01).

Cada regra vira uma restrição do Pydantic. O 422 devolve só `field` e `type`
(`core/errors.py`); a tela traduz o `type` para a mensagem em português, como
`slug_unavailable` → "Endereço indisponível".
"""

import re
from datetime import time
from functools import cache
from typing import Annotated, Literal, Self
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

DEFAULT_TIMEZONE = "America/Sao_Paulo"
QUARTER_HOUR_MIN = 15

SLUG_PATTERN = re.compile(r"[a-z0-9-]{3,40}")

# Caminhos que o site usa ou pode usar na raiz do domínio: uma barbearia com um
# desses slugs esconderia a página do sistema (ou o contrário).
RESERVED_SLUGS = frozenset(
    {
        "admin",
        "ajuda",
        "api",
        "assets",
        "barbezy",
        "cancelar",
        "conta",
        "entrar",
        "login",
        "painel",
        "privacidade",
        "sair",
        "static",
        "suporte",
        "termos",
        "www",
    }
)


def _check_slug(slug: str) -> str:
    if not SLUG_PATTERN.fullmatch(slug) or slug in RESERVED_SLUGS:
        raise PydanticCustomError("slug_unavailable", "Endereço indisponível")
    return slug


@cache
def _iana_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _check_timezone(name: str) -> str:
    # Compara com a lista oficial em vez de abrir o arquivo do fuso pelo nome
    # recebido, que poderia ser um caminho como "../etc/passwd".
    if name not in _iana_timezones():
        raise PydanticCustomError("invalid_timezone", "Fuso horário inválido")
    return name


def _check_local_time(value: time) -> time:
    # A jornada é horário de relógio no fuso da barbearia; um horário com fuso
    # próprio seria ambíguo, e comparar com um sem fuso lança TypeError.
    if value.tzinfo is not None:
        raise PydanticCustomError("time_with_timezone", "Informe o horário sem fuso")
    # Na grade de 15 min dos horários livres (domain/slots.py), uma jornada às
    # 09:10 deixaria 5 minutos sem uso; por isso só :00, :15, :30 e :45.
    if value.minute % QUARTER_HOUR_MIN or value.second or value.microsecond:
        raise PydanticCustomError("not_quarter_hour", "Use horários de 15 em 15 minutos")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Slug = Annotated[str, AfterValidator(_check_slug)]
TimeZoneName = Annotated[str, AfterValidator(_check_timezone)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
LocalTime = Annotated[time, AfterValidator(_check_local_time)]
Category = Literal["haircut", "beard", "combo", "other"]


class BarbershopCreate(BaseModel):
    name: Name
    slug: Slug
    timezone: TimeZoneName = DEFAULT_TIMEZONE
    accent_color: HexColor


class ServiceCreate(BaseModel):
    name: Name
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = (
        None
    )
    duration_min: Annotated[int, Field(ge=15, le=240, multiple_of=15)]
    price_cents: Annotated[int, Field(ge=0)]
    category: Category


class WorkingHoursRange(BaseModel):
    """Uma faixa da jornada. `weekday` segue o Python: 0 = segunda, 6 = domingo."""

    weekday: Annotated[int, Field(ge=0, le=6)]
    start: LocalTime
    end: LocalTime

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end <= self.start:
            raise PydanticCustomError("end_before_start", "O fim deve ser depois do início")
        return self


class WeeklySchedule(BaseModel):
    """Jornada semanal de um barbeiro (TEN-07): faixas do mesmo dia não se sobrepõem."""

    ranges: list[WorkingHoursRange]

    @field_validator("ranges")
    @classmethod
    def _no_overlap(cls, ranges: list[WorkingHoursRange]) -> list[WorkingHoursRange]:
        ordered = sorted(ranges, key=lambda item: (item.weekday, item.start))
        for previous, current in zip(ordered, ordered[1:], strict=False):
            # Encostar (09:00-13:00 e 13:00-18:00) pode; invadir não.
            if previous.weekday == current.weekday and current.start < previous.end:
                raise PydanticCustomError("overlapping_ranges", "Faixas sobrepostas")
        return ranges
