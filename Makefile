BIN ?= .venv/bin
PYTHON ?= $(BIN)/python

.PHONY: setup test test-all lint fmt type run worker mcp up clean

setup:
	python3 -m venv .venv
	$(BIN)/pip install -e ".[dev]"

test:
	$(BIN)/pytest

test-all:
	$(BIN)/pytest -m ""

lint:
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests
	$(BIN)/lint-imports

fmt:
	$(BIN)/ruff format src tests
	$(BIN)/ruff check --fix src tests

type:
	$(BIN)/mypy

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache dist build *.egg-info
	find src tests -name __pycache__ -type d -exec rm -rf {} +
