"""Configuração compartilhada do pytest."""

import pytest

NO_TESTS_COLLECTED = 5


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    # Pasta de testes ainda vazia não é falha: sem isto o gate quebra antes de existir teste.
    if exitstatus == NO_TESTS_COLLECTED:
        session.exitstatus = 0
