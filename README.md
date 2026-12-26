# ci-triage-agent

Finds the root cause of a failed CI build from its log and recommends a fix.

Built in small phases; it does not call a model yet.

## Develop

Needs [uv](https://docs.astral.sh/uv/).

```bash
make install   # create .venv and install dependencies
make lint      # ruff and mypy
make test      # pytest
```
