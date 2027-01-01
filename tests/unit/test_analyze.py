from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from anthropic import AnthropicBedrock

from ci_triage.analyze import analyze
from ci_triage.cli import main as cli

LOG = Path(__file__).parents[1] / "fixtures" / "logs" / "case-g02-secret-maven.log"


class FakeClient:
    def __init__(self, stop_reason: str = "end_turn") -> None:
        self.stop_reason = stop_reason
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **request: Any) -> SimpleNamespace:
        self.requests.append(request)
        text = SimpleNamespace(type="text", text="Root cause: heap too small")
        return SimpleNamespace(stop_reason=self.stop_reason, content=[text])


def test_analyze_command_prints_the_answer_and_sends_no_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeClient()
    monkeypatch.setattr(cli, "AnthropicBedrock", lambda **_: fake)
    for name in ("MODEL_ID", "AWS_REGION", "AWS_PROFILE"):
        monkeypatch.setenv(name, "test")

    assert cli.main(["analyze", str(LOG)]) == 0
    assert capsys.readouterr().out == "Root cause: heap too small\n"

    sent = str(fake.requests)
    assert "OutOfMemoryError" in sent and "[REDACTED:aws_key]" in sent
    for secret in (
        "AKIA" + "IOSFODNN7EXAMPLE",
        "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY",
        "Sup3rS3cretPetclinic",
    ):
        assert secret not in sent


def test_unfinished_answer_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="max_tokens"):
        analyze("log", cast(AnthropicBedrock, FakeClient("max_tokens")), "model")


def test_missing_variable_is_one_line_and_exit_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MODEL_ID", raising=False)
    assert cli.main(["analyze", str(LOG)]) == 1
    assert capsys.readouterr().err == "error: MODEL_ID is not set (see .env.example)\n"
