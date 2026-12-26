from importlib.metadata import version

import ci_triage


def test_package_is_installed() -> None:
    assert ci_triage.__doc__
    assert version("ci-triage-agent")
