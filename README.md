# hr_mitra

HR Mitra — AI-assisted hiring: job openings, CV screening and AI phone screens.

## Repository layout

| Path        | Description                                                               |
| ----------- | ------------------------------------------------------------------------- |
| `frontend/` | React + TypeScript web app. See [frontend/README.md](frontend/README.md). |
| `backend/`  | Python + FastAPI API. See [backend/README.md](backend/README.md).         |

## Getting started

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python), Node 22+
and Docker.

```bash
make install   # dependencies for both apps, plus the git commit hooks
make check     # run every check CI runs
make up        # the whole backend stack in containers
```

## Commands

`make help` lists every target. The Makefile only delegates — the real
configuration lives in `backend/pyproject.toml` and `frontend/package.json`.

| Target              | What it does                                            |
| ------------------- | ------------------------------------------------------- |
| `make install`      | Install all dependencies and the commit hooks           |
| `make format`       | Format all code                                         |
| `make format-check` | Verify formatting without writing                       |
| `make lint`         | Lint all code                                           |
| `make typecheck`    | Type-check all code                                     |
| `make test`         | Run all tests                                           |
| `make check`        | Everything CI runs: format-check, lint, typecheck, test |
| `make hooks`        | Run every commit hook against the whole repo            |
| `make up`           | Start the local stack in containers                     |
| `make down`         | Stop the local stack, keeping its data                  |
| `make logs`         | Follow the local stack's logs                           |
| `make migrate`      | Apply database migrations (never runs on app start)     |
| `make run-backend`  | Backend dev server on http://localhost:8000             |
| `make run-frontend` | Frontend dev server on http://localhost:5173            |

Every target except `hooks` and the two `run-*` ones has `backend-` and
`frontend-` variants to run one side only, e.g. `make backend-test` or
`make frontend-lint`.

## Local stack

`make up` builds both application images and brings up the whole thing, waiting
until every service reports healthy. It is the local form of the **dev**
environment, on the same major versions that run on GCP. The app is then on
<http://localhost:13000>.

| Service | Image                    | Stands in for  | Host port |
| ------- | ------------------------ | -------------- | --------- |
| `web`   | built from `frontend/`   | Cloud Run      | 13000     |
| `api`   | built from `backend/`    | Cloud Run      | 8000      |
| `db`    | `postgres:16-alpine`     | Cloud SQL      | 15432     |
| `redis` | `redis:7-alpine`         | Memorystore    | 16379     |
| `gcs`   | `fake-gcs-server`        | Cloud Storage  | 14443     |

Everything but the API sits on an offset host port, bound to `127.0.0.1` only, so
another project's stack can run at the same time and none of this is reachable
from the network. Change any of them in `.env` — `make up` creates that file
from [.env.example](.env.example) the first time, and never overwrites it after.

- **[compose.yaml](compose.yaml) is the production-shaped stack**; the API runs
  `python -m app`, the same entrypoint that ships.
  **[compose.override.yaml](compose.override.yaml) adds the dev conveniences** —
  `backend/app` bind-mounted read-only and `uvicorn --reload` on top of it —
  and Docker layers it on automatically. To run the stack the way production
  does, use `docker compose -f compose.yaml up`.
- **`web` is the built bundle**, served by nginx exactly as Cloud Run will serve
  it — not a dev server. It has no hot reload on purpose; for that, run
  `make run-frontend` alongside the stack. Its API base URL is compiled in at
  build time (`VITE_API_BASE_URL`), so changing it means rebuilding the image.
- **Data lives in named volumes** and survives `make down`. To throw it away,
  `docker compose down -v`; T04a adds a `dev-reset` target for this.
- **Nothing restarts itself.** A container that dies stays dead so you notice,
  rather than looping and hiding a broken boot behind a healthy-looking stack.

The API talks to PostgreSQL since T04 and reports ready only once the database
answers; `make migrate` applies the schema, which the app never does itself.
Redis and the GCS emulator are not wired up yet — that arrives with the worker
(T11) and storage (T09) work.

## Commit hooks

`make install` installs [pre-commit](https://pre-commit.com/) hooks, configured
in [.pre-commit-config.yaml](.pre-commit-config.yaml). On every commit they run
against **staged files only** and reject the commit when something is wrong:

- **Formatting and linting** — ruff on the backend, prettier and eslint on the
  frontend, through the same versions `make` uses. The formatters fix the file
  and fail the commit; re-stage and commit again.
- **Secrets** — [gitleaks](https://github.com/gitleaks/gitleaks) blocks keys and
  tokens, and `.env` files cannot be committed at all. Document new settings in
  `backend/.env.example` with a dummy value.
- **Hygiene** — trailing whitespace, missing final newline, merge-conflict
  markers, oversized files and invalid YAML/TOML/JSON.
- **Committing to `main`** is blocked; work on a branch.

`mypy` and the tests are deliberately left out so committing stays fast — they
run in `make check` and CI. `make hooks` runs everything against the whole repo.

To get past a hook you believe is wrong, `git commit --no-verify` works, but
`make check` and CI will still run: fix the cause rather than the symptom.
