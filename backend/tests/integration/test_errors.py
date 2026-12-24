"""NFR-05, NFR-06 e NFR-08: erro 500 genérico, Sentry com tracing e sem dados pessoais."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport
from sentry_sdk.types import Event

from app.core.config import Settings
from app.main import create_app


class SentryEmMemoria(Transport):
    """Faz o papel do servidor do Sentry: guarda os eventos em vez de mandá-los pela rede."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        super().__init__(options)
        self.eventos: list[Event] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        evento = envelope.get_event()
        if evento is not None:
            self.eventos.append(evento)


@pytest.fixture
def sentry() -> Iterator[SentryEmMemoria]:
    transporte = SentryEmMemoria()
    sentry_sdk.init(dsn="https://chave@sentry.invalid/1", transport=transporte)
    yield transporte
    sentry_sdk.get_client().close()
    sentry_sdk.init()  # desliga o Sentry para os outros testes


@pytest.mark.req("NFR-05")
def test_excecao_nao_tratada_500_e_sentry(sentry: SentryEmMemoria) -> None:
    app = create_app(Settings(sentry_dsn=None))

    @app.get("/api/explode")
    async def explode() -> None:
        raise RuntimeError("senha do banco: segredo-interno")

    client = TestClient(app, raise_server_exceptions=False)
    resposta = client.get("/api/explode")
    sentry_sdk.flush()

    assert resposta.status_code == 500
    assert resposta.json() == {
        "code": "INTERNAL_ERROR",
        "message": "Algo deu errado, tente de novo",
    }
    assert "segredo-interno" not in resposta.text
    assert "Traceback" not in resposta.text

    excecoes = [
        excecao
        for evento in sentry.eventos
        for excecao in evento.get("exception", {}).get("values", [])
    ]
    assert len(excecoes) == 1
    assert excecoes[0]["type"] == "RuntimeError"
    assert excecoes[0]["value"] == "senha do banco: segredo-interno"


@pytest.fixture
def desliga_sentry_no_fim() -> Iterator[None]:
    yield
    sentry_sdk.get_client().close()
    sentry_sdk.init()


@pytest.mark.req("NFR-06")
def test_sentry_amostra_10_por_cento_dos_traces(
    desliga_sentry_no_fim: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # NFR-06: só o SENTRY_DSN definido, como em produção; a taxa vem do padrão.
    # Pasta vazia e variável removida: um backend/.env local não muda o resultado.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SENTRY_TRACES_SAMPLE_RATE", raising=False)
    create_app(Settings(sentry_dsn="https://chave@sentry.invalid/1"))

    opcoes = sentry_sdk.get_client().options
    assert sentry_sdk.get_client().is_active()
    assert opcoes["traces_sample_rate"] == 0.1


@pytest.mark.req("NFR-08")
def test_logs_enviados_ao_sentry_saem_sem_dados_pessoais(
    desliga_sentry_no_fim: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # NFR-08: o que vai ao Sentry junto com um erro também não pode levar e-mail nem
    # telefone de um log. O Sentry é iniciado pelo próprio create_app, como em produção.
    transporte = SentryEmMemoria()
    init_original = sentry_sdk.init
    monkeypatch.setattr(
        sentry_sdk, "init", lambda **opcoes: init_original(transport=transporte, **opcoes)
    )
    app = create_app(Settings(sentry_dsn="https://chave@sentry.invalid/1"))
    # Montados em tempo de execução, como dados reais: o Sentry manda as linhas de código
    # ao redor do erro, e um e-mail escrito no código apareceria ali.
    email, telefone = "ana" + "@exemplo.com", "(11) 98765" + "-4321"

    @app.get("/api/explode")
    async def explode() -> None:
        logging.getLogger("app.agenda").info("lembrete para %s, %s", email, telefone)
        raise RuntimeError("falhou")

    TestClient(app, raise_server_exceptions=False).get("/api/explode")
    sentry_sdk.flush()

    enviado = json.dumps(transporte.eventos)
    assert "RuntimeError" in enviado  # o erro chegou ao Sentry
    assert email not in enviado
    assert telefone not in enviado
