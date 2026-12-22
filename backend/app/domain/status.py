"""Máquina de estados do agendamento (AGD-09).

Toda mudança de status passa por `transition`. A tabela é fechada: o que não
está nela é proibido, e a API responde 409 INVALID_TRANSITION (T34).
"""

from enum import StrEnum


class AppointmentStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"
    CANCELED_BY_CLIENT = "CANCELED_BY_CLIENT"
    CANCELED_BY_SHOP = "CANCELED_BY_SHOP"
    NO_SHOW = "NO_SHOW"


class Event(StrEnum):
    COMPLETE = "COMPLETE"
    CANCEL_BY_CLIENT = "CANCEL_BY_CLIENT"
    CANCEL_BY_SHOP = "CANCEL_BY_SHOP"
    MARK_NO_SHOW = "MARK_NO_SHOW"


_TRANSITIONS: dict[tuple[AppointmentStatus, Event], AppointmentStatus] = {
    (AppointmentStatus.CONFIRMED, Event.COMPLETE): AppointmentStatus.COMPLETED,
    (AppointmentStatus.CONFIRMED, Event.CANCEL_BY_CLIENT): AppointmentStatus.CANCELED_BY_CLIENT,
    (AppointmentStatus.CONFIRMED, Event.CANCEL_BY_SHOP): AppointmentStatus.CANCELED_BY_SHOP,
    (AppointmentStatus.CONFIRMED, Event.MARK_NO_SHOW): AppointmentStatus.NO_SHOW,
}


class InvalidTransition(Exception):
    """O evento não é permitido a partir do status atual."""

    def __init__(self, current: AppointmentStatus, event: Event) -> None:
        super().__init__(f"Transição inválida: {current} + {event}")
        self.current = current
        self.event = event


def transition(current: AppointmentStatus, event: Event) -> AppointmentStatus:
    """Devolve o novo status ou lança InvalidTransition."""
    try:
        return _TRANSITIONS[(current, event)]
    except KeyError:
        raise InvalidTransition(current, event) from None
