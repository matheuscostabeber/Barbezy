"""Plugin do marcador `req`: liga o teste ao critério da spec que ele prova.

Carregado pelo `addopts` do pyproject.toml (`-p tests.req_marker`).

    @pytest.mark.req("AUTH-02")
    def test_sixth_attempt_returns_429(): ...

Com `pytest -v`, a linha do teste passa a mostrar o ID antes do resultado
(`...::test_sixth_attempt_returns_429 AUTH-02 PASSED`). É essa linha que as
provas da tasks.md procuram. O nome do teste não muda, então rodar um teste
pelo nome (`pytest arquivo.py::test_x`) continua igual.
"""

from collections.abc import Generator

import pytest

REQ_PROPERTY = "req"


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "req(*ids): IDs dos requisitos da spec que o teste prova")


def requirement_ids(item: pytest.Item) -> list[str]:
    """IDs do teste, do arquivo (pytestmark) e da classe, sem repetir e em ordem."""
    return sorted({req for marker in item.iter_markers(REQ_PROPERTY) for req in marker.args})


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        for marker in item.iter_markers(REQ_PROPERTY):
            if not marker.args:
                raise pytest.UsageError(
                    f"O marcador req precisa de pelo menos um ID ({item.nodeid})"
                )


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    ids = requirement_ids(item)
    if ids:
        # O relatório não conhece o item; guardar aqui deixa o ID chegar ao hook abaixo.
        report.user_properties.append((REQ_PROPERTY, " ".join(ids)))
    return report


def pytest_report_teststatus(
    report: pytest.TestReport, config: pytest.Config
) -> tuple[str, str, str] | None:
    ids = dict(report.user_properties).get(REQ_PROPERTY)
    # Só o resultado do teste em si; preparo, skip e xfail ficam com as palavras de sempre.
    if not ids or report.when != "call" or hasattr(report, "wasxfail"):
        return None
    if report.passed:
        return "passed", ".", f"{ids} PASSED"
    if report.failed:
        return "failed", "F", f"{ids} FAILED"
    return None
