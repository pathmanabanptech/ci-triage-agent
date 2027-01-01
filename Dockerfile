FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src src
RUN uv sync --locked --no-dev
RUN useradd app
USER app
EXPOSE 8080
CMD [".venv/bin/uvicorn", "ci_triage.api:app", "--host", "0.0.0.0", "--port", "8080"]
