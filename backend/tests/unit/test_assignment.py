"""AGD-04 e SRV-02: overrides por barbeiro e faixa de preço ("a partir de")."""

from uuid import UUID

import pytest

from app.domain.assignment import (
    MemberService,
    PriceRange,
    Terms,
    price_range,
    terms_for,
)

BASE = Terms(price_cents=5000, duration_min=30)
ANA = UUID("00000000-0000-0000-0000-00000000000a")
BRUNO = UUID("00000000-0000-0000-0000-00000000000b")
CAIO = UUID("00000000-0000-0000-0000-00000000000c")


@pytest.mark.req("SRV-02")
def test_override_of_price_and_duration_per_member() -> None:
    both = MemberService(ANA, enabled=True, price_cents=7000, duration_min=45)

    assert terms_for(BASE, both) == Terms(price_cents=7000, duration_min=45)


@pytest.mark.req("SRV-02")
def test_override_fields_are_independent() -> None:
    only_price = MemberService(ANA, enabled=True, price_cents=7000)
    only_duration = MemberService(BRUNO, enabled=True, duration_min=45)

    assert terms_for(BASE, only_price) == Terms(price_cents=7000, duration_min=30)
    assert terms_for(BASE, only_duration) == Terms(price_cents=5000, duration_min=45)


@pytest.mark.req("SRV-02")
def test_member_without_override_uses_service_terms() -> None:
    assert terms_for(BASE, MemberService(ANA, enabled=True)) == BASE


@pytest.mark.req("SRV-02")
def test_override_of_zero_price_is_kept() -> None:
    # Preço 0 é um override válido, não "sem override".
    assert terms_for(BASE, MemberService(ANA, enabled=True, price_cents=0)).price_cents == 0


@pytest.mark.req("AGD-04")
def test_price_range_between_eligible_members() -> None:
    members = [
        MemberService(ANA, enabled=True, price_cents=4000),
        MemberService(BRUNO, enabled=True),  # usa o preço base, 5000
        MemberService(CAIO, enabled=False, price_cents=9000),  # não faz o serviço
    ]

    assert price_range(BASE, members) == PriceRange(min_cents=4000, max_cents=5000)


@pytest.mark.req("AGD-04")
def test_price_range_with_a_single_eligible_member_is_one_price() -> None:
    members = [MemberService(ANA, enabled=True, price_cents=6000)]

    assert price_range(BASE, members) == PriceRange(min_cents=6000, max_cents=6000)


@pytest.mark.req("AGD-04")
def test_price_range_without_eligible_members_is_none() -> None:
    assert price_range(BASE, [MemberService(ANA, enabled=False)]) is None
    assert price_range(BASE, []) is None
