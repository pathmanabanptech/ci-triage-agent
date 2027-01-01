from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from anthropic import AnthropicError
from botocore.exceptions import BotoCoreError  # type: ignore[import-untyped]
from fastapi.testclient import TestClient

from ci_triage import api
from ci_triage.analyze import Diagnosis

ANSWER = Diagnosis(
    category="test", root_cause="bug", fix="fix it", evidence=[], assumptions=[], confidence="low"
)
SECRET = "Sup3rS3cretPetclinic"
http = TestClient(api.app)


def use_model(monkeypatch: pytest.MonkeyPatch, parse: Callable[..., Any]) -> None:
    client = SimpleNamespace(messages=SimpleNamespace(parse=parse))
    monkeypatch.setattr(api, "bedrock_client", lambda: client)
    monkeypatch.setenv("MODEL_ID", "test")


def test_ping() -> None:
    assert http.get("/ping").json() == {"status": "Healthy"}


def test_returns_the_diagnosis_and_sends_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[dict[str, Any]] = []

    def parse(**request: Any) -> SimpleNamespace:
        requests.append(request)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=ANSWER)

    use_model(monkeypatch, parse)
    reply = http.post("/invocations", json={"log": f"password={SECRET}\nFAILURE: boom"})
    assert reply.status_code == 200
    assert reply.json() == ANSWER.model_dump()
    assert "FAILURE: boom" in str(requests) and SECRET not in str(requests)


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({}, 422),
        ({"log": ""}, 422),
        ({"log": " \n"}, 422),
        ({"log": [SECRET]}, 422),
        ({"wrong": SECRET}, 422),
        ({"log": SECRET + "x" * api.MAX_LOG_CHARS}, 413),
    ],
)
def test_bad_input_is_refused_without_repeating_it(body: dict[str, Any], status: int) -> None:
    reply = http.post("/invocations", json=body)
    assert reply.status_code == status
    assert SECRET not in reply.text


def bad_answer(**_: Any) -> None:
    Diagnosis.model_validate({"category": SECRET})  # the ValidationError quotes its input


def api_error(**_: Any) -> None:
    raise AnthropicError(SECRET)


def aws_error(**_: Any) -> None:
    raise BotoCoreError


@pytest.mark.parametrize("parse", [bad_answer, api_error, aws_error])
def test_failed_model_call_is_502_without_log_text(
    parse: Callable[..., None], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    use_model(monkeypatch, parse)
    reply = http.post("/invocations", json={"log": "FAILURE: boom"})
    assert reply.status_code == 502
    assert "model call failed" in caplog.text
    assert SECRET not in reply.text + caplog.text
