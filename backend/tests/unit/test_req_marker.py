"""O marcador `req` põe o ID do requisito na linha do pytest -v, antes do resultado.

É por essa linha que cada critério da spec é provado (`run unit | AUTH-02 PASSED`).
"""

from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "req_marker.py"


@pytest.fixture
def run(pytester: pytest.Pytester) -> pytest.Pytester:
    # O pytest interno roda numa pasta temporária, sem o pyproject; o plugin entra como conftest.
    pytester.makeconftest(PLUGIN.read_text(encoding="utf-8"))
    return pytester


def test_passed_test_shows_its_requirement_id(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        @pytest.mark.req("AUTH-02")
        def test_limit():
            pass
        """
    )

    result = run.runpytest("-v")

    result.assert_outcomes(passed=1)
    result.stdout.fnmatch_lines(["*::test_limit AUTH-02 PASSED*"])


def test_failed_test_shows_its_requirement_id(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        @pytest.mark.req("AUTH-02")
        def test_limit():
            assert False
        """
    )

    result = run.runpytest("-v")

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*::test_limit AUTH-02 FAILED*"])


def test_ids_from_module_and_function_are_joined_without_repeats(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        pytestmark = pytest.mark.req("CAN-06")

        @pytest.mark.req("CAN-07", "CAN-06")
        def test_no_show():
            pass
        """
    )

    result = run.runpytest("-v")

    result.stdout.fnmatch_lines(["*::test_no_show CAN-06 CAN-07 PASSED*"])


def test_parametrized_cases_keep_their_ids(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        @pytest.mark.req("CAN-04")
        @pytest.mark.parametrize("minutes", [240], ids=["exact"])
        def test_reschedule(minutes):
            pass
        """
    )

    result = run.runpytest("-v")

    result.stdout.fnmatch_lines(["*::test_reschedule[[]exact[]] CAN-04 PASSED*"])


def test_unmarked_skipped_and_xfail_tests_keep_the_default_words(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        def test_plain():
            pass

        @pytest.mark.req("AUTH-02")
        @pytest.mark.skip(reason="depois")
        def test_skipped():
            pass

        @pytest.mark.req("AUTH-02")
        @pytest.mark.xfail(reason="bug conhecido")
        def test_expected_failure():
            assert False

        @pytest.mark.req("AUTH-02")
        @pytest.mark.xfail(reason="bug conhecido")
        def test_unexpected_pass():
            pass
        """
    )

    result = run.runpytest("-v")

    result.stdout.fnmatch_lines(
        [
            "*::test_plain PASSED*",
            "*::test_skipped SKIPPED*",
            "*::test_expected_failure XFAIL*",
            "*::test_unexpected_pass XPASS*",
        ]
    )
    result.stdout.no_fnmatch_line("*AUTH-02*")


def test_marker_without_id_is_an_error(run: pytest.Pytester) -> None:
    run.makepyfile(
        """
        import pytest

        @pytest.mark.req()
        def test_nothing():
            pass
        """
    )

    result = run.runpytest("-v")

    result.stderr.fnmatch_lines(["*req precisa de pelo menos um ID*"])
    assert result.ret != 0


def test_unknown_marker_fails_the_run(run: pytest.Pytester) -> None:
    # --strict-markers no projeto: um "reqs" digitado errado não passa calado.
    run.makepyfile(
        """
        import pytest

        @pytest.mark.reqs("AUTH-02")
        def test_typo():
            pass
        """
    )

    result = run.runpytest("-v", "--strict-markers")

    assert result.ret != 0
