.PHONY: install lint format test

install:
	uv sync

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests
	uv run mypy

format:
	uv run ruff check --fix src tests
	uv run ruff format src tests

test:
	uv run pytest
