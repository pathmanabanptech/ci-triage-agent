# ci-triage-agent

Finds the root cause of a failed CI build from its log and recommends a fix.

Built in small phases; it does not call a model yet.

## Use

```bash
uv run ci-triage prepare path/to/job.log   # or - to read stdin
```

Prints the short excerpt a model would see: colour codes and timestamps removed, secrets
redacted, and original line numbers kept (`>` marks the first fatal error, `*` the last
`Caused by:` in its stack trace, `!` a cancelled or timed-out job).

## Develop

Needs [uv](https://docs.astral.sh/uv/).

```bash
make install   # create .venv and install dependencies
make lint      # ruff and mypy
make test      # pytest
```
