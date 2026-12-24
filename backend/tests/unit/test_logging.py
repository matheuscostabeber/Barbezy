"""NFR-07 e NFR-08: logs em JSON no stdout, sem e-mail nem telefone."""

import json
import logging
from collections.abc import Iterator
from datetime import datetime

import pytest

from app.core.logging import configurar_logging


@pytest.fixture(autouse=True)
def restaura_logging() -> Iterator[None]:
    raiz = logging.getLogger()
    handlers, nivel = raiz.handlers[:], raiz.level
    yield
    raiz.handlers, raiz.level = handlers, nivel


def linhas_do_stdout(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().out.strip().splitlines()


@pytest.mark.req("NFR-07")
def test_log_sai_em_json_no_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configurar_logging()

    logging.getLogger("app.agenda").info("agendamento %s criado", 42)

    linhas = linhas_do_stdout(capsys)
    assert len(linhas) == 1
    log = json.loads(linhas[0])
    assert set(log) == {"horario", "nivel", "origem", "mensagem"}
    assert log["nivel"] == "INFO"
    assert log["origem"] == "app.agenda"
    assert log["mensagem"] == "agendamento 42 criado"
    horario = datetime.fromisoformat(log["horario"])
    assert horario.utcoffset() is not None  # horário com fuso, sem ambiguidade


@pytest.mark.req("NFR-08")
def test_log_troca_email_e_telefone_por_removido(capsys: pytest.CaptureFixture[str]) -> None:
    configurar_logging()
    log = logging.getLogger("app.notificacoes")

    log.warning("falha ao enviar para %s", "joao.silva+barba@gmail.com")
    log.warning("cliente ligou do (11) 98765-4321")
    log.warning("lembrete para +55 11 3456-7890 e 21987654321")
    log.warning("cliente 12345 remarcou o agendamento 987")

    mensagens = [json.loads(linha)["mensagem"] for linha in linhas_do_stdout(capsys)]
    assert mensagens == [
        "falha ao enviar para [removido]",
        "cliente ligou do [removido]",
        "lembrete para [removido] e [removido]",
        # IDs continuam: é por eles que um log identifica pessoas e registros.
        "cliente 12345 remarcou o agendamento 987",
    ]


@pytest.mark.req("NFR-08")
def test_excecao_no_log_tambem_sai_sem_dados_pessoais(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configurar_logging()

    try:
        raise ValueError("e-mail inválido: maria@exemplo.com.br")
    except ValueError:
        logging.getLogger("app.auth").exception("cadastro falhou")

    log = json.loads(linhas_do_stdout(capsys)[0])
    assert log["nivel"] == "ERROR"
    assert "ValueError" in log["excecao"]
    assert "maria@exemplo.com.br" not in log["excecao"]
    assert "[removido]" in log["excecao"]


@pytest.mark.req("NFR-08")
def test_log_de_acesso_nao_mostra_o_ip_do_cliente(capsys: pytest.CaptureFixture[str]) -> None:
    configurar_logging()

    # Mesmo formato e argumentos que o uvicorn usa no log de cada requisição.
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "189.40.12.7:51234", "GET", "/api/health", "1.1", 200
    )

    log = json.loads(linhas_do_stdout(capsys)[0])
    assert log["mensagem"] == '[removido] - "GET /api/health HTTP/1.1" 200'
