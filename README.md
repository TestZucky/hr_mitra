# HR Mitra

AI-assisted hiring for independent HRs: post an opening, drop in a pile of CVs,
and get back a ranked shortlist with reasons, then let an AI voice interviewer
run the first phone screen in the candidate's browser.

> **Status: archived.** HR Mitra ran in production at hrmitra.online from
> October to December 2026 and has since been shut down. The code is public as
> a portfolio project. It still runs fully on a laptop with `make up`.

## What it does

- **Openings from a JD.** Upload or paste a job description and the opening is
  drafted from it: title, skills, years, salary with its period, country and
  currency, work rights. Openings move DRAFT, OPEN, HOLD, CLOSED.
- **CV screening.** Each CV (PDF or DOCX) is read by an LLM into structured
  facts, then plain Python decides. Every CV gets a match % against the job; a
  per-opening bar turns it into PASS, REVIEW (a 5-point grey area) or REJECT,
  and hard rules such as minimum years always hold. The model reads, the code
  decides, so the same CV gets the same answer every time. Files that are not
  CVs (a JD or an offer letter dropped in by mistake) are skipped and the credit
  goes back. See [how screening decides](docs/how-screening-decides.md).
- **AI voice interview.** A candidate who passes gets an emailed link to a
  10-minute call in the browser, no phone line needed. A realtime OpenAI voice
  model asks technical questions written from that JD and that CV, follows up,
  and checks work mode, notice, salary and work rights. The server listens in
  on a sideband connection, records and transcribes the call, and code scores
  it. The HR can override any AI reject. See
  [the voice interview](docs/voice-interview.md).
- **The HR's day.** An attention panel for what needs a decision, a full
  candidate funnel per opening, a time-saved calculator, and links that follow
  the opening (closing a role quietly cancels unused interview links).
- **Accounts and plans.** Self sign-up with email codes, a new-device sign-in
  code, a free allowance, and a pay-as-you-scan credit design
  ([plans and credits](docs/plans-and-credits.md)).
- **Owner tools.** An admin dashboard, a background-task monitor, and Grafana
  dashboards with real alert rules.

## Stack

| Layer | Built with |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, React Router |
| API | Python, FastAPI, SQLAlchemy (async) on PostgreSQL 16, Alembic migrations |
| Background work | Taskiq workers and a scheduler on Redis |
| AI | OpenAI models for CV reading and the realtime voice interview, Whisper for transcripts |
| Files | Google Cloud Storage with signed URLs (a GCS emulator locally) |
| Email | Resend in prod, a logging mailer locally |
| Observability | Prometheus, Grafana, Sentry, structured JSON logs |
| Deploy | Docker Compose on one VM behind Caddy, HTTPS by Let's Encrypt |

The backend is organised by feature, each folder layered routes, resource,
service, repository, model. The design is written up in
[architecture](docs/architecture-hld.md), [the database schema](docs/database-schema.md),
[authentication](docs/authentication.md) and [where data goes](docs/data-processing.md).

## Try it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 22+. Set
`OPENAI_API_KEY` in the `.env` that `make up` creates to turn on screening and
the voice interview.

```bash
make install     # dependencies and commit hooks
make up          # the whole stack in containers
make dev-reset   # a fresh database with the owner account admin@email.com / Admin@12345
make seed        # optional demo HRs and openings
```

Then open <http://localhost:13000>. Sample job descriptions and synthetic CVs
to upload are in [testdata/](testdata/).

## Repository layout

| Path        | Description                                                               |
| ----------- | ------------------------------------------------------------------------- |
| `frontend/` | React + TypeScript web app. See [frontend/README.md](frontend/README.md). |
| `backend/`  | Python + FastAPI API. See [backend/README.md](backend/README.md).         |
| `ops/`      | Alert rules, the dashboard's queries and one runbook per alert (T28.3).  |
| `docs/`     | [Environments](docs/environments.md), [database schema](docs/database-schema.md), [where data goes](docs/data-processing.md). |

## Getting started

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python), Node 22+
and Docker.

```bash
make install   # dependencies for both apps, plus the git commit hooks
make up        # the whole backend stack in containers
make test      # the test suite
```

## Commands

`make help` lists every target. The Makefile only delegates — the real
configuration lives in `backend/pyproject.toml` and `frontend/package.json`.

| Target              | What it does                                          |
| ------------------- | ----------------------------------------------------- |
| `make install`      | Backend and frontend dependencies, plus commit hooks  |
| `make up`           | Start the local stack, and nothing else               |
| `make down`         | Stop the local stack, keeping its data                |
| `make links`        | Every address: app, API, Admin, Queue, Grafana        |
| `make logs`         | Watch each container in its own pane (`RAW=1` plain)  |
| `make db`           | Open a psql shell on the local database               |
| `make migrate-up`   | Apply migrations (never runs on app start)            |
| `make migrate-down` | Roll back the last migration                          |
| `make seed`         | Add the demo HRs and jobs to dev (idempotent)         |
| `make dev-reset`    | Rebuild dev: drop, migrate, add the owner account     |
| `make test`         | Run the tests — see below for one file or one case    |

**Three commands, not one.** `make up` starts the stack and returns.
`make links` prints where everything is listening, and `make logs` opens the
dashboard — each on its own, whenever you want it, without restarting anything.

**Where things are.** `make links` reads the ports back from compose rather
than from `.env`, so it is right even after a `WEB_PORT=…` nobody remembers
setting. The address worth knowing is that **the API is served under `/api` on
the frontend's own origin** — one site, which is what keeps the session cookie
working (D11). Its own port stays published for `curl` and the tests.

**Watching the product.** `make up` starts Prometheus and Grafana with the rest,
so there is always history to look back on. The Product health dashboard —
requests, latency, the screening backlog, tasks, model calls, emails and tokens,
from `ops/dashboard.md` — is at http://localhost:13001/d/hr-mitra, with no login
(it is bound to localhost); Prometheus on http://localhost:19090/alerts shows
the real alert rules from `ops/alerts.yaml` and whether any would fire. `make
links` prints both, and an owner's Profile page links to the dashboard.

**Watching the stack.** `make logs` is a dashboard: one box per container,
live, with the backend's JSON logs laid out as `time  LEVEL  message  key=value`
and each box's border showing that service's health. `q` closes it and leaves
everything running. Keys: `z` zoom a box, `c` clear it, `x` clear all, `y` copy
it, `n` line numbers, `w` wrap, `p` hold the scroll, `/` filter every box at
once. It needs a terminal and `uv`; without either — in CI, or through a pipe —
it falls back to plain `docker compose logs`, which `RAW=1` also asks for
directly. The dashboard is [tools/stack_logs.py](tools/stack_logs.py) and pulls
its one dependency into a throwaway environment, so it adds nothing to the
backend's.

**Editing while it runs.** The api, worker and scheduler containers mount
`backend/app` and restart themselves on a `.py` change, so a fix reaches all
three without a rebuild. The frontend is the exception by design: the `web`
container serves the real built bundle, and hot reload there is
`npm --prefix frontend run dev` on port 5173 against the same API.

That is the whole list on purpose: `make` is for operating the stack and for
the loops you run many times a day. Running a single tool is already a single
command — `uv run ruff format .`, `npm run lint` — and those are documented in
[backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md). A target that only renames one of
them earns nothing and has to be kept in step forever.

**Running one test.** `T` takes anything pytest takes:

```bash
make test                                                   # everything
make test T=tests/test_db.py                                # one file
make test T=tests/test_db.py::test_a_synchronous_driver_is_refused
make test T="-k uuid7"                                      # by name
```

**Testing a migration before you push it.** The stack has to be up; then prove
it goes both ways rather than only forwards:

```bash
make migrate-up && make migrate-down && make migrate-up
```

## Local stack

`make up` builds both application images and brings up the whole thing, waiting
until every service reports healthy. It is the **dev**
environment, the only one besides prod, and prod runs the same stack with prod
settings on one VM. The app is then on
<http://localhost:13000>.

| Service | Image                    | In prod (one VM)  | Host port |
| ------- | ------------------------ | ----------------- | --------- |
| `web`   | built from `frontend/`   | The same image    | 13000     |
| `api`   | built from `backend/`    | The same image    | 8000      |
| `db`    | `postgres:16-alpine`     | The same image    | 15432     |
| `redis` | `redis:7-alpine`         | The same image    | 16379     |
| `gcs`   | `fake-gcs-server`        | A real GCS bucket | 14443     |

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
- **`web` is the built bundle**, served by nginx exactly as prod will serve
  it, not a dev server. It has no hot reload on purpose; for that, run
  `npm --prefix frontend run dev` alongside the stack. Its API base URL is compiled in at
  build time (`VITE_API_BASE_URL`), so changing it means rebuilding the image.
- **Data lives in named volumes** and survives `make down`. To throw it away
  and rebuild, `make dev-reset` — it drops the schema, migrates, and creates
  one account, the owner **`admin@email.com` / `Admin@12345`** (verified, and
  on dev's `OWNER_EMAILS`, so `/admin` works at once). No demo data: that is
  `make seed`. It refuses to run unless `APP_ENV` is `dev`.
- **This stack is dev.** There is no deployed dev or staging, to save money;
  the next stop after this stack is prod. [docs/environments.md](docs/environments.md) is the runbook: what lives
  where, how to reset dev, why real data never leaves prod, and the checklist a
  story follows when it adds an external provider.
- **Nothing restarts itself.** A container that dies stays dead so you notice,
  rather than looping and hiding a broken boot behind a healthy-looking stack.

The API talks to PostgreSQL since T04 and reports ready only once the database
answers; `make migrate-up` applies the schema, which the app never does itself.
Redis and the GCS emulator are not wired up yet — that arrives with the worker
(T11) and storage (T09) work.

## Commit hooks

`make install` installs [pre-commit](https://pre-commit.com/) hooks, configured
in [.pre-commit-config.yaml](.pre-commit-config.yaml). On every **commit** they
run against **staged files only** and reject the commit when something is wrong:

- **Formatting and linting** — ruff on the backend, prettier and eslint on the
  frontend, through the same versions `make` uses. The formatters fix the file
  and fail the commit; re-stage and commit again.
- **Secrets** — [gitleaks](https://github.com/gitleaks/gitleaks) blocks keys and
  tokens, and `.env` files cannot be committed at all. Document new settings in
  `backend/.env.dev.example` and `backend/.env.prod.example` with a dummy value.
- **Hygiene** — trailing whitespace, missing final newline, merge-conflict
  markers, oversized files and invalid YAML/TOML/JSON.
- **Committing to `main`** is blocked; work on a branch.

On every **push** they run the slow checks, for whichever half of the repo the
push touches: `mypy` and `make test` for the backend; typecheck, tests, build
and the CSP check for the frontend. The backend tests need `make up` — without
the stack the database suites skip. To run every hook against the whole repo:
`uv run --project backend pre-commit run --all-files` (commit set) and the same
with `--hook-stage pre-push` (push set).

**This is the CI.** The GitHub workflow no longer runs on its own, to keep the
private repo inside its free Actions minutes; it is run by hand (Actions → CI
→ Run workflow) when a clean environment is worth it, and it is the only place
the image build and scans run. So `--no-verify` skips the only check a change
gets: fix the cause rather than the symptom.
## Scanning

Two scans run on the manual CI workflow (and the dependency scan locally, below),
and **neither covers the other**:

| Runs on          | Finds                                                                   | Where                                             |
| ---------------- | ----------------------------------------------------------------------- | ------------------------------------------------- |
| The built images | OS packages, and the Python runtime packages that ship in `/app/.venv`  | `Images` job, Trivy action                        |
| The lockfiles    | Every npm package, every Python package, **including development ones** | `Dependencies` job, `tools/check-dependencies.sh` |

A JavaScript dependency is compiled into the bundle and leaves no trace in the
web image — that image is nginx plus static files, so scanning it reports
Alpine packages and nothing else. An OS package is in no lockfile. Development
dependencies ship in neither image, while running in CI with the repository
checked out.

Both gate on **HIGH and CRITICAL, fixed only**: a CVE with no patch available
is not something a pull request can act on, and a gate nobody can pass is a
gate that gets switched off. Exceptions go in
[.trivyignore.yaml](.trivyignore.yaml), each naming one rule, one path and the
reason.

Run the dependency scan yourself with `tools/check-dependencies.sh` — the same
command CI runs.
