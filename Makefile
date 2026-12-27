USE_UV ?= 1
BIN ?= .venv/bin
PYTHON ?= $(BIN)/python

EMPTY :=
SPACE := $(EMPTY) $(EMPTY)

ifeq ($(USE_UV),1)
	EXEC := uv run$(SPACE)
else
	EXEC := $(BIN)/
endif

.PHONY: setup test test-all lint fmt type run worker mcp up clean

setup:
ifeq ($(USE_UV),1)
	uv sync --all-extras
else
	python3 -m venv .venv
	$(BIN)/pip install -e ".[dev]"
endif

run:
	$(EXEC)python -m voicemcp.api

worker:
	$(EXEC)python -m voicemcp.worker

mcp:
	$(EXEC)python -m voicemcp.mcp_server

up:
	docker compose up --build

test:
	$(EXEC)pytest

test-all:
	$(EXEC)pytest -m ""

lint:
	$(EXEC)ruff check src tests
	$(EXEC)ruff format --check src tests
	$(EXEC)lint-imports

fmt:
	$(EXEC)ruff format src tests
	$(EXEC)ruff check --fix src tests

type:
	$(EXEC)mypy

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache dist build *.egg-info
	find src tests -name __pycache__ -type d -exec rm -rf {} +
