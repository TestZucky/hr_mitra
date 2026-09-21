# HR Mitra — the front door for this repo.
#
# Only two kinds of target belong here: operating the local stack (up, down,
# logs, db, migrate, run-*) and the one gate that has to pass before a branch
# is pushed (check). Wrapping a tool that is already one command away —
# `uv run ruff format .`, `npm run lint` — is not worth a target; those are in
# backend/README.md and frontend/README.md, and a wrapper only adds a second
# name for the same thing that then has to be kept in step.

BACKEND := backend
FRONTEND := frontend

UV := uv run --project $(BACKEND)
NPM := npm --prefix $(FRONTEND)
COMPOSE := docker compose

.DEFAULT_GOAL := help

.PHONY: help install up down logs db migrate run-backend run-frontend check

help: ## List the available targets
	@echo "Usage: make <target>"
	@echo
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install dependencies for both apps and the git commit hooks
	cd $(BACKEND) && uv sync
	$(NPM) ci
	$(UV) pre-commit install

up: .env ## Start the local stack: frontend, API, PostgreSQL, Redis, GCS emulator
	$(COMPOSE) up --build --detach --wait

down: ## Stop the local stack, keeping its data
	$(COMPOSE) down

logs: ## Follow the local stack's logs
	$(COMPOSE) logs --follow

# The credentials come from the container's own environment, so they are never
# duplicated here. $$ escapes make's expansion so the container's shell does it.
db: ## Open a psql shell on the local database
	$(COMPOSE) exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

# Never run on application start: several instances booting at once would race,
# and one bad migration would stop all of them from starting. Deployed
# environments run this as their own release step (T27.2).
migrate: ## Apply database migrations (alembic upgrade head)
	cd $(BACKEND) && uv run alembic upgrade head

run-backend: ## Start the backend dev server (http://localhost:8000)
	cd $(BACKEND) && uv run uvicorn app.main:create_app --factory --reload

run-frontend: ## Start the frontend dev server (http://localhost:5173)
	$(NPM) run dev

check: ## Run every check CI runs: format, lint, types, tests
	$(UV) ruff format --check $(BACKEND)
	$(UV) ruff check $(BACKEND)
	cd $(BACKEND) && uv run mypy
	cd $(BACKEND) && uv run pytest
	$(NPM) run format:check
	$(NPM) run lint
	$(NPM) run typecheck

# No prerequisites, so this runs only when .env is missing — a later edit to
# .env.example must never silently overwrite someone's local values.
.env:
	cp .env.example .env
