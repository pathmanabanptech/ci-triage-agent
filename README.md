# ci-triage-agent

Finds the root cause of a failed CI build from its log and recommends a fix.

Built in small phases. The model is Claude on Amazon Bedrock.

## Use

```bash
uv run ci-triage prepare path/to/job.log   # or - to read stdin
```

Prints the short excerpt a model would see: colour codes and timestamps removed, secrets
redacted, and original line numbers kept (`>` marks the first fatal error, `*` the last
`Caused by:` in its stack trace, `!` a cancelled or timed-out job).

```bash
cp .env.example .env
aws login --profile ci-triage
uv run --env-file .env ci-triage analyze path/to/job.log
```

Sends that excerpt to the model and prints JSON: `category`, `root_cause`, `fix`, `evidence`
(line numbers and quotes) and `confidence`.

## Develop

Needs [uv](https://docs.astral.sh/uv/).

```bash
make install   # create .venv and install dependencies
make lint      # ruff and mypy
make test      # pytest
```
