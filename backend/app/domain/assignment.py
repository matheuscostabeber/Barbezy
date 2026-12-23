"""Overrides por barbeiro e faixa de preço (AGD-04, SRV-02).

Funções puras. O cliente sempre escolhe o barbeiro; a faixa serve para a lista
de serviços mostrar "a partir de" o menor preço quando os barbeiros cobram
valores diferentes.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Terms:
    """Preço e duração que valem para um agendamento."""

    price_cents: int
    duration_min: int


@dataclass(frozen=True)
class MemberService:
    """Um barbeiro em um serviço: se faz o serviço e os overrides dele."""

    member_id: UUID
    enabled: bool
    price_cents: int | None = None
    duration_min: int | None = None


@dataclass(frozen=True)
class PriceRange:
    min_cents: int
    max_cents: int


def terms_for(service: Terms, member: MemberService) -> Terms:
    """Usa o override do barbeiro quando existe; cada campo vale sozinho."""
    return Terms(
        price_cents=service.price_cents if member.price_cents is None else member.price_cents,
        duration_min=service.duration_min if member.duration_min is None else member.duration_min,
    )


def price_range(service: Terms, members: Iterable[MemberService]) -> PriceRange | None:
    """Faixa mín–máx entre os barbeiros que fazem o serviço; None se nenhum faz.

    `min_cents` é o "a partir de"; se for igual a `max_cents`, o preço é único.
    """
    prices = [terms_for(service, member).price_cents for member in members if member.enabled]
    if not prices:
        return None
    return PriceRange(min_cents=min(prices), max_cents=max(prices))
