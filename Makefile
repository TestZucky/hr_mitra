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

.PHONY: help install up down monitor links logs db migrate-up migrate-down seed dev-reset test

help: ## List the available targets
	@echo "Usage: make <target>"
	@echo
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install backend and frontend dependencies, and the git commit hooks
	cd $(BACKEND) && uv sync
	npm --prefix $(FRONTEND) ci
	uv run --project $(BACKEND) pre-commit install

# Starts the stack and stops. It used to print the addresses and then open the
# log dashboard, which made one command do three things and gave you no way to
# ask for them separately — `make links` and `make logs` are those two, and
# each can now be run on its own, at any time, without restarting anything.
up: .env ## Start the local stack, waiting until every service is healthy
	$(COMPOSE) up --build --detach --wait

# `--profile monitoring` so `make monitor`'s containers stop too; without it
# compose leaves them running, still scraping a stack that is gone.
down: ## Stop the local stack, keeping its data
	$(COMPOSE) --profile monitoring down

# Prometheus and Grafana beside a running stack, and where to open them. Not
# part of `make up`: most sessions do not need them, and they are two more
# images to pull. Needs the stack up — that is what they scrape.
monitor: .env ## Start Prometheus and Grafana, and print where to open them
	$(COMPOSE) --profile monitoring up --detach --wait prometheus grafana
	@printf '\n  Grafana      http://localhost:%s   (the dashboard opens first)\n' "$$($(COMPOSE) port grafana 3000 | cut -d: -f2)"
	@printf '  Prometheus   http://localhost:%s/alerts   (the alert rules, live)\n\n' "$$($(COMPOSE) port prometheus 9090 | cut -d: -f2)"

# The addresses are read back from compose rather than from .env, so they are
# the ports actually published even when someone has overridden one — and they
# are right after a `WEB_PORT=…` that nobody remembers setting.
links: ## Print the addresses this stack is serving on
	@if [ -z "$$($(COMPOSE) port web 8080 2>/dev/null)" ]; then \
		printf '\n  Nothing is published — the stack is not up. `make up`\n\n'; \
		exit 0; \
	fi; \
	web=$$($(COMPOSE) port web 8080 | cut -d: -f2); \
	api=$$($(COMPOSE) port api 8000 | cut -d: -f2); \
	printf '\n  Frontend      http://localhost:%s\n' "$$web"; \
	printf '  API           http://localhost:%s/api\n' "$$web"; \
	printf '                the app and the API are one origin (D11), and this\n'; \
	printf '                is the address the browser actually uses\n'; \
	printf '  API, direct   http://localhost:%s   (curl, the tests, no proxy)\n' "$$api"; \
	printf '  API docs      http://localhost:%s/docs\n' "$$api"; \
	printf '  GCS emulator  http://localhost:%s\n' "$$($(COMPOSE) port gcs 4443 | cut -d: -f2)"; \
	printf '  PostgreSQL    %s   (make db)\n' "$$($(COMPOSE) port db 5432)"; \
	printf '  Redis         %s\n\n' "$$($(COMPOSE) port redis 6379)"; \
	owners=$$($(COMPOSE) exec -T api printenv OWNER_EMAILS 2>/dev/null); \
	printf '  Admin         http://localhost:%s/admin\n' "$$web"; \
	printf '  Queue         http://localhost:%s/admin?tab=queue\n' "$$web"; \
	printf '                only for an address on OWNER_EMAILS: %s\n\n' "$${owners:-nobody}"; \
	grafana=$$($(COMPOSE) port grafana 3000 2>/dev/null | cut -d: -f2); \
	if [ -n "$$grafana" ]; then \
		printf '  Grafana       http://localhost:%s\n' "$$grafana"; \
		printf '  Prometheus    http://localhost:%s/alerts\n\n' "$$($(COMPOSE) port prometheus 9090 | cut -d: -f2)"; \
	else \
		printf '  Grafana and Prometheus are not running — `make monitor`\n\n'; \
	fi; \
	printf '  Working on the frontend? `npm --prefix frontend run dev` serves it\n'; \
	printf '  at http://localhost:5173, proxying /api to the same stack.\n\n'

# This only *watches* a stack that is already up: `q` closes the dashboard and
# leaves every container running, where `docker compose up` without --detach
# would stop them all on Ctrl+C. That is the trap the split avoids, and why
# `make up` detaches and this is a command of its own.
#
# Three ways out of the dashboard, in order of how likely they are:
#   * no terminal attached (CI, `make up | tee`), so there is nothing to draw on
#   * RAW=1, when you want plain interleaved output to pipe into something
#   * no `uv`, which the dashboard runs on
# Each falls back to plain `docker compose logs`, and CI never blocks.
logs: ## Watch each container in its own pane (RAW=1 for plain output)
	@if [ ! -t 1 ] || [ -n "$(RAW)" ] || ! command -v uv >/dev/null 2>&1; then \
		$(COMPOSE) logs --follow; \
	else \
		uv run --quiet tools/stack_logs.py; \
	fi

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
# rather than a chain of the steps above, so the guard runs before the drop
# does — not after the tables are already gone.
#
# **dev-reset leaves nothing behind**: the schema and no rows. Sign up through
# the product afterwards. `make seed` is the opt-in for demo data, and it is
# deliberately not part of a reset — seed data is a convenience that quietly
# becomes the thing you end up testing against.
seed: ## Add the demo HRs and jobs to the dev database (idempotent)
	cd $(BACKEND) && uv run python -m app.seed

# **The restart is part of the reset, not a nicety.** Dropping the schema leaves
# the api, worker and scheduler each holding a pool of asyncpg connections whose
# prepared statements are keyed to the tables that have just gone, so the first
# request to reuse one dies with `InvalidCachedStatementError` — a 500 on the
# verification link you just pulled out of the logs, which then works on a
# second click. SQLAlchemy clears the cache in response to that error, so it
# heals itself and looks like a flake; a fresh process never has it. `restart`
# exits 0 with the stack down or never started, so this is safe either way.
#
# `restart` returns the moment the containers are started, not when they are
# serving — so the `up --wait` behind it is what makes the command finish at a
# point where signing up actually works. Without it, `make dev-reset && curl`
# is a connection refused.
dev-reset: ## Rebuild the dev database from nothing: drop, migrate, add the owner admin@email.com
	cd $(BACKEND) && uv run python -m app.dev_reset
	$(COMPOSE) restart api worker scheduler
	$(COMPOSE) up --detach --wait --no-deps api worker scheduler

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
