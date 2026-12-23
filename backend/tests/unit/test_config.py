"""SECRET_KEY: a chave padrão só serve na máquina local."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_secret_key_is_refused_outside_local() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(ambiente="production")


def test_own_secret_key_is_accepted_outside_local() -> None:
    assert Settings(ambiente="production", secret_key="x" * 64).secret_key == "x" * 64
