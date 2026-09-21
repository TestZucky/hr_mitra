# HR Mitra — the front door for this repo.
#
# Every target here only delegates to the backend (uv) or frontend (npm)
# tooling. The real configuration lives in backend/pyproject.toml and
# frontend/package.json; nothing is configured twice.

BACKEND := backend
FRONTEND := frontend

# pre-commit lives in the backend's dev dependency group, so uv.lock pins the
# one version everyone gets. `uv run` syncs that environment on demand.
PRE_COMMIT := uv run --project $(BACKEND) pre-commit
COMPOSE := docker compose

.DEFAULT_GOAL := help

.PHONY: help \
	install backend-install frontend-install hooks-install hooks \
	format backend-format frontend-format \
	format-check backend-format-check frontend-format-check \
	lint backend-lint frontend-lint \
	typecheck backend-typecheck frontend-typecheck \
	test backend-test frontend-test \
	check up down logs migrate run-backend run-frontend

help: ## List the available targets
	@echo "Usage: make <target>"
	@echo
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-22s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: backend-install frontend-install hooks-install ## Install dependencies and the git hooks

backend-install: ## Install backend dependencies (uv sync)
	cd $(BACKEND) && uv sync

frontend-install: ## Install frontend dependencies (npm ci)
	cd $(FRONTEND) && npm ci

hooks-install: ## Install the git pre-commit hooks
	$(PRE_COMMIT) install

hooks: ## Run every pre-commit hook against the whole repo
	$(PRE_COMMIT) run --all-files

format: backend-format frontend-format ## Format all code

backend-format: ## Format the backend (ruff)
	cd $(BACKEND) && uv run ruff format .

frontend-format: ## Format the frontend (prettier)
	cd $(FRONTEND) && npm run format

format-check: backend-format-check frontend-format-check ## Verify formatting without writing

backend-format-check: ## Verify backend formatting
	cd $(BACKEND) && uv run ruff format --check .

frontend-format-check: ## Verify frontend formatting
	cd $(FRONTEND) && npm run format:check

lint: backend-lint frontend-lint ## Lint all code

backend-lint: ## Lint the backend (ruff check)
	cd $(BACKEND) && uv run ruff check .

frontend-lint: ## Lint the frontend (eslint)
	cd $(FRONTEND) && npm run lint

typecheck: backend-typecheck frontend-typecheck ## Type-check all code

backend-typecheck: ## Type-check the backend (mypy, strict)
	cd $(BACKEND) && uv run mypy

frontend-typecheck: ## Type-check the frontend (tsc)
	cd $(FRONTEND) && npm run typecheck

test: backend-test frontend-test ## Run all tests

backend-test: ## Run the backend tests (pytest)
	cd $(BACKEND) && uv run pytest

frontend-test: ## Run the frontend tests
	@echo "No frontend test runner yet — nothing to run."

check: format-check lint typecheck test ## Run every check CI runs

up: .env ## Start the local stack: frontend, API, PostgreSQL, Redis, GCS emulator
	$(COMPOSE) up --build --detach --wait

down: ## Stop the local stack, keeping its data
	$(COMPOSE) down

logs: ## Follow the local stack's logs
	$(COMPOSE) logs --follow

# Never run on application start: several instances booting at once would race,
# and one bad migration would stop all of them from starting. Deployed
# environments run this as their own release step (T27.2).
migrate: ## Apply database migrations (alembic upgrade head)
	cd $(BACKEND) && uv run alembic upgrade head

# No prerequisites, so this runs only when .env is missing — a later edit to
# .env.example must never silently overwrite someone's local values.
.env:
	cp .env.example .env

run-backend: ## Start the backend dev server (http://localhost:8000)
	cd $(BACKEND) && uv run uvicorn app.main:create_app --factory --reload

run-frontend: ## Start the frontend dev server (http://localhost:5173)
	cd $(FRONTEND) && npm run dev
