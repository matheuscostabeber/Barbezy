"""Barbeiro "qualquer um", overrides e faixa de preço (AGD-03, AGD-04, SRV-02).

Funções puras. Quem chama já filtrou os candidatos do "qualquer um": barbeiros
habilitados para o serviço e livres no horário escolhido.
"""

from collections.abc import Iterable, Sequence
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


@dataclass(frozen=True)
class Candidate:
    """Barbeiro livre no horário e quantos agendamentos ocupantes tem no dia."""

    member_id: UUID
    busy_count: int


def terms_for(service: Terms, member: MemberService) -> Terms:
    """Usa o override do barbeiro quando existe; cada campo vale sozinho."""
    return Terms(
        price_cents=service.price_cents if member.price_cents is None else member.price_cents,
        duration_min=service.duration_min if member.duration_min is None else member.duration_min,
    )


def price_range(service: Terms, members: Iterable[MemberService]) -> PriceRange | None:
    """Faixa mín–máx entre os barbeiros que fazem o serviço; None se nenhum faz."""
    prices = [terms_for(service, member).price_cents for member in members if member.enabled]
    if not prices:
        return None
    return PriceRange(min_cents=min(prices), max_cents=max(prices))


def pick_any_member(candidates: Sequence[Candidate]) -> UUID | None:
    """O menos ocupado no dia; no empate, o menor id (mesma ordem do Postgres)."""
    if not candidates:
        return None
    return min(
        candidates, key=lambda candidate: (candidate.busy_count, candidate.member_id)
    ).member_id
