# Common developer tasks. Run `make help` to list them.
PY ?= python3
VENV ?= .venv
BIN = $(VENV)/bin

.PHONY: help venv run run-sandbox test lint format shortcuts-doc deb install uninstall clean

help:            ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

venv:            ## Create .venv with the app and dev tools
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q -e ".[dev]"

run:             ## Run the app from source (uses your real data)
	$(BIN)/python -m focus_pomodoro --dashboard

run-sandbox:     ## Run from source with throwaway data in ./.sandbox
	FOCUS_POMODORO_HOME=$(CURDIR)/.sandbox FOCUS_POMODORO_KEY=focus-pomodoro-dev $(BIN)/python -m focus_pomodoro --dashboard

test:            ## Run the test suite (headless)
	QT_QPA_PLATFORM=offscreen $(BIN)/pytest

lint:            ## Check code style and common bugs
	$(BIN)/ruff check src tests

format:          ## Auto-fix what ruff can fix
	$(BIN)/ruff check --fix src tests

shortcuts-doc:   ## Regenerate docs/SHORTCUTS.md from the code
	PYTHONPATH=src $(BIN)/python -m focus_pomodoro.ui.shortcuts > docs/SHORTCUTS.md

deb:             ## Build dist/focus-pomodoro_<version>_<arch>.deb
	./packaging/deb/build-deb.sh

install:         ## Install the newest .deb from dist/ (asks for your password)
	./packaging/deb/install-deb.sh

uninstall:       ## Remove the installed package (your data is kept)
	sudo apt remove -y focus-pomodoro

clean:           ## Remove build output
	rm -rf build dist/*.deb .pytest_cache .ruff_cache src/*.egg-info
	find . -name __pycache__ -prune -exec rm -rf {} +
