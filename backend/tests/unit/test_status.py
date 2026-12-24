"""AGD-09: só CONFIRMED pode ir para um dos 4 estados finais."""

import itertools

import pytest

from app.domain.status import AppointmentStatus, Event, InvalidTransition, transition

pytestmark = pytest.mark.req("AGD-09")

ALLOWED = {
    (AppointmentStatus.CONFIRMED, Event.COMPLETE): AppointmentStatus.COMPLETED,
    (AppointmentStatus.CONFIRMED, Event.CANCEL_BY_CLIENT): AppointmentStatus.CANCELED_BY_CLIENT,
    (AppointmentStatus.CONFIRMED, Event.CANCEL_BY_SHOP): AppointmentStatus.CANCELED_BY_SHOP,
    (AppointmentStatus.CONFIRMED, Event.MARK_NO_SHOW): AppointmentStatus.NO_SHOW,
}

FORBIDDEN = [pair for pair in itertools.product(AppointmentStatus, Event) if pair not in ALLOWED]


@pytest.mark.parametrize(("current", "event"), list(ALLOWED))
def test_allowed_transitions(current: AppointmentStatus, event: Event) -> None:
    assert transition(current, event) is ALLOWED[(current, event)]


@pytest.mark.parametrize(("current", "event"), FORBIDDEN)
def test_other_transitions_raise(current: AppointmentStatus, event: Event) -> None:
    with pytest.raises(InvalidTransition) as raised:
        transition(current, event)

    assert raised.value.current is current
    assert raised.value.event is event


def test_final_states_cannot_change() -> None:
    # Os 4 estados finais não aceitam nenhum evento (16 combinações).
    finals = set(AppointmentStatus) - {AppointmentStatus.CONFIRMED}
    assert finals == set(ALLOWED.values())
    assert sum(1 for current, _ in FORBIDDEN if current in finals) == len(finals) * len(Event)


def test_status_values_match_database() -> None:
    # Os valores vão para a coluna status do banco (design.md, AD-015).
    assert {status.value for status in AppointmentStatus} == {
        "CONFIRMED",
        "COMPLETED",
        "CANCELED_BY_CLIENT",
        "CANCELED_BY_SHOP",
        "NO_SHOW",
    }
