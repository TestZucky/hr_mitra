# HR Mitra — the front door for this repo.
#
# Only two kinds of target belong here: operating the local stack, and the
# loops you run many times a day (tests, migrations). Wrapping a tool that is
# already one command away — `uv run ruff format .`, `npm run lint` — is not
# worth a target; those live in backend/README.md and frontend/README.md, and a
# wrapper only adds a second name that then has to be kept in step.

BACKEND := backend
FRONTEND := frontend
COMPOSE := docker compose

.DEFAULT_GOAL := help

.PHONY: help install up down logs db migrate-up migrate-down seed dev-reset test

help: ## List the available targets
	@echo "Usage: make <target>"
	@echo
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install backend and frontend dependencies, and the git commit hooks
	cd $(BACKEND) && uv sync
	npm --prefix $(FRONTEND) ci
	uv run --project $(BACKEND) pre-commit install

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

# Migrations never run on application start: several instances booting at once
# would race, and one bad migration would stop all of them from starting.
# Deployed environments run migrate-up as their own release step (T27.2).
#
# Before pushing a new migration, prove it goes both ways on the local stack:
#
#     make migrate-up && make migrate-down && make migrate-up
#
migrate-up: ## Apply migrations (alembic upgrade head)
	cd $(BACKEND) && uv run alembic upgrade head

migrate-down: ## Roll back the last migration (alembic downgrade -1)
	cd $(BACKEND) && uv run alembic downgrade -1

# Both refuse to run unless APP_ENV is dev: they write and destroy wholesale,
# and a confirmation prompt is answered by reflex. dev-reset is one command
# rather than a chain of the three above, so the guard runs before the drop
# does — not after the tables are already gone.
seed: ## Add the demo HRs and jobs to the dev database (idempotent)
	cd $(BACKEND) && uv run python -m app.seed

dev-reset: ## Rebuild the dev database from nothing: drop, migrate, seed
	cd $(BACKEND) && uv run python -m app.dev_reset

# T takes anything pytest takes, so one file, one case or a name filter:
#
#     make test
#     make test T=tests/test_db.py
#     make test T=tests/test_db.py::test_a_synchronous_driver_is_refused
#     make test T="-k uuid7"
#
test: ## Run the tests; one file or case with T=<file>, T=<file>::<test>
	cd $(BACKEND) && uv run pytest $(T)

# No prerequisites, so this runs only when .env is missing — a later edit to
# .env.example must never silently overwrite someone's local values.
.env:
	cp .env.example .env
