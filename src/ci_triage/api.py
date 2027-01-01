"""HTTP API with the two paths AWS AgentCore needs.

Logs may hold secrets, so no error reply or server log may contain log text.
"""

import logging
import os

from anthropic import AnthropicError
from botocore.exceptions import BotoCoreError  # type: ignore[import-untyped]
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ci_triage.analyze import Diagnosis, analyze, bedrock_client
from ci_triage.processing.prepare import prepare_log

MAX_LOG_CHARS = 5_000_000
INVALID = 'the body must be JSON: {"log": "<text>"}, and the log must not be empty'

logger = logging.getLogger(__name__)
app = FastAPI()


class InvocationsRequest(BaseModel):
    log: str


@app.exception_handler(RequestValidationError)
def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    """Replace FastAPI's default reply, which repeats the input."""
    return JSONResponse({"detail": INVALID}, status_code=422)


@app.get("/ping")
def ping() -> dict[str, str]:
    return {"status": "Healthy"}


# Plain def: it runs in a thread, so /ping still answers during a model call.
@app.post("/invocations")
def ingest_log(logrequest: InvocationsRequest) -> Diagnosis:
    if len(logrequest.log) > MAX_LOG_CHARS:
        raise HTTPException(413, f"the log is longer than {MAX_LOG_CHARS} characters")
    if not logrequest.log.strip():
        raise HTTPException(422, INVALID)
    text = prepare_log(logrequest.log).text
    model = os.environ["MODEL_ID"]
    client = bedrock_client()
    try:
        return analyze(text, client, model)
    except (AnthropicError, BotoCoreError, RuntimeError) as e:
        # No traceback: its cause can quote the log. RuntimeError messages are fixed text.
        reason = str(e) if isinstance(e, RuntimeError) else type(e).__name__
        logger.error("model call failed: %s", reason)
        raise HTTPException(502, "the model call failed") from None
