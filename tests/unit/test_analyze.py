from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from anthropic import AnthropicBedrock

from ci_triage.analyze import Diagnosis, analyze
from ci_triage.cli import main as cli

LOG = Path(__file__).parents[1] / "fixtures" / "logs" / "case-g02-secret-maven.log"
ANSWER = """{"category": "resources", "root_cause": "heap too small", "fix": "raise -Xmx",
"evidence": [{"line": 4081, "quote": "OutOfMemoryError"}],
"assumptions": ["the heap is set in pom.xml"], "confidence": "high"}"""


class FakeClient:
    def __init__(self, answer: str = ANSWER, stop_reason: str = "end_turn") -> None:
        self.answer = answer
        self.stop_reason = stop_reason
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    def parse(self, **request: Any) -> SimpleNamespace:
        self.requests.append(request)
        # Like the SDK: no output for an empty reply, ValidationError for bad JSON.
        parsed = request["output_format"].model_validate_json(self.answer) if self.answer else None
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=parsed)


def test_analyze_command_prints_valid_json_and_sends_no_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeClient()
    monkeypatch.setattr(cli, "AnthropicBedrock", lambda **_: fake)
    for name in ("MODEL_ID", "AWS_REGION", "AWS_PROFILE"):
        monkeypatch.setenv(name, "test")

    assert cli.main(["analyze", str(LOG)]) == 0
    printed = Diagnosis.model_validate_json(capsys.readouterr().out)
    assert printed == Diagnosis.model_validate_json(ANSWER)

    sent = str(fake.requests)
    assert "OutOfMemoryError" in sent and "[REDACTED:aws_key]" in sent
    for secret in (
        "AKIA" + "IOSFODNN7EXAMPLE",
        "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY",
        "Sup3rS3cretPetclinic",
    ):
        assert secret not in sent


@pytest.mark.parametrize(
    ("answer", "stop_reason", "message"),
    [
        ("", "refusal", "no diagnosis: refusal"),
        (ANSWER[:50], "max_tokens", "not a complete"),
        (ANSWER.replace("resources", "unknown"), "end_turn", "not a complete"),
        (ANSWER.replace("assumptions", "other"), "end_turn", "not a complete"),
    ],
)
def test_unusable_answer_is_an_error(answer: str, stop_reason: str, message: str) -> None:
    client = cast(AnthropicBedrock, FakeClient(answer, stop_reason))
    with pytest.raises(RuntimeError, match=message):
        analyze("log", client, "model")


def test_missing_variable_is_one_line_and_exit_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MODEL_ID", raising=False)
    assert cli.main(["analyze", str(LOG)]) == 1
    assert capsys.readouterr().err == "error: MODEL_ID is not set (see .env.example)\n"
