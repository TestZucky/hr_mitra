# HR Mitra — Backend

Python 3.13 + FastAPI + Pydantic v2 + PostgreSQL 16 (SQLAlchemy 2 + Alembic).

## Getting started

Requires [uv](https://docs.astral.sh/uv/); it installs the right Python for you.

```bash
uv sync                  # create .venv and install dependencies
cp .env.dev.example .env # local configuration
make up                  # (from the repo root) PostgreSQL, Redis and the GCS emulator
make migrate-up          # (from the repo root) apply database migrations
uv run uvicorn app.main:create_app --factory --reload   # http://localhost:8000/docs
```

The app will not start without `DATABASE_URL`, so the stack has to be up (or
some other PostgreSQL reachable) before the server will boot.

Deployed environments run `python -m app` instead (see [Health and shutdown](#health-and-shutdown)).

## Commands

| Command                        | What it does                           |
| ------------------------------ | -------------------------------------- |
| `uv run ruff format .`         | Format                                 |
| `uv run ruff format --check .` | Verify formatting without writing      |
| `uv run ruff check .`          | Lint (add `--fix` to autofix)          |
| `uv run mypy`                  | Type-check (strict)                    |
| `uv run pytest`                | Tests                                  |
| `uv add <package>`             | Add a dependency (`--dev` for tooling) |
| `uv run alembic upgrade head`  | Apply migrations (`make migrate-up`)   |
| `uv run alembic downgrade -1`  | Undo the last migration                |
| `uv run python -m app.seed`    | Seed dev demo data (`make seed`)       |
| `uv run python -m app.dev_reset` | Rebuild dev (`make dev-reset`)       |

## Project structure

```
app/
├── __main__.py             `python -m app` — the production entrypoint
├── main.py                 create_app() — the application factory
├── seed.py                 Dev demo data (`make seed`); dev-only
├── dev_reset.py            Drop, migrate, seed (`make dev-reset`); dev-only
├── features/               One folder per feature; importing it registers every table
│   ├── hr_users/           The customer, and the tenant everything hangs off
│   ├── jobs/               Job openings
│   └── audit_logs/         The append-only trail every feature writes to
└── core/                   Cross-cutting infrastructure
    ├── config.py           Settings, loaded and validated at startup
    ├── db.py               Engine, session per request, readiness check, Base
    ├── errors.py           Application error types (AppError and its subclasses)
    ├── error_handlers.py   Error → problem+json responses, unhandled-error middleware
    ├── health.py           /health/live, /health/ready and readiness checks
    ├── logs.py             JSON log format, logging setup, the current trace ID
    ├── ownership.py        Who the caller is, and the Scope owned rows go through
    ├── redis.py            Redis client and its readiness check
    ├── request_limits.py   Refuses an oversized request before its body is read
    ├── request_logging.py  Trace ID + one access-log line per request
    └── storage.py          The private GCS bucket, signed downloads, and a fake
alembic/
├── env.py                  Migration environment; takes its URL from Settings
└── versions/               One file per migration
tests/
```

## Configuration

All configuration comes from environment variables, declared in
`app/core/config.py` and documented per environment in
[`.env.dev.example`](.env.dev.example) and
[`.env.prod.example`](.env.prod.example). Locally they are read from `.env`;
deployed environments set real environment variables.

- The app validates its configuration at startup and **refuses to boot** when a
  value is missing or invalid. The error names the variable, never its value.
- Defaults are the production-safe ones (for example, API docs are off). A
  setting with no safe default gets no default.
- When adding a setting: add the field to `Settings`, add it to both
  `.env.*.example` files with a dummy value, and never commit a real secret.

### Environments

`APP_ENV` is `dev`, `prod` or `test`, and it is the only thing that selects
configuration. **Business code never branches on it**: environments differ by
the values they are given and by which provider implementation is wired in at
startup, so `if env == "dev"` in a service is always the wrong answer.

It **defaults to `prod`**, the strict one, so an environment that forgets to say
what it is gets the guards rather than escaping them. The startup log line names
the environment, which is the quickest way to spot a deploy that took the wrong
configuration.

[`docs/environments.md`](../docs/environments.md) is the runbook for both
environments: what lives where, how to reset dev, and the rules about prod data.

> **An `.env` written before `APP_ENV` existed has none**, so it defaults to
> `prod` and the app refuses to start, complaining about `DOCS_ENABLED`. Add
> `APP_ENV=dev` to it, or copy `.env.dev.example` over it.

In prod the app refuses to boot with a dev convenience left on —
`prod_violations()` in `app/core/config.py` is the list, today `DOCS_ENABLED`,
`LOG_LEVEL=DEBUG`, `EMAIL_PROVIDER=log`, `STORAGE_SIGNER=dev-key` and a storage
endpoint pointing at an emulator. Refusing to boot is the safe failure: the
previous revision keeps serving, where booting with the schema published does not.
**A story that adds an external provider adds its line to that list**, so its
fake or sandbox client cannot reach real users.

## Dev data

```bash
make seed        # add the demo HRs and their jobs; safe to run repeatedly
make dev-reset   # drop the schema, migrate, seed — dev rebuilt from nothing
```

- **Two demo HRs**, not one: ownership isolation (D10, T05) is the kind of thing
  you want to be able to see by hand, and one tenant cannot show it. Their
  addresses are on the reserved `.test` domain, so none of them can reach a real
  inbox.
- **The seed is idempotent** — it looks before it inserts and reports what it
  created, so a second run visibly does nothing.
- **Both demo HRs share the password `Demo-Password-Not-Secret-1`**, so dev can
  actually be signed in to. It satisfies `PASSWORD_RULES`, which the seed
  bypasses by hashing directly — a dev password the product would refuse at
  signup is a developer working to different rules than their users. Their
  addresses are marked confirmed for the same reason: signing in is refused
  until they are (T06.4c), and `.test` reaches no inbox. Both are written only
  when the HR is created, so an older dev database picks them up with
  `make dev-reset`, not `make seed`.
- **Both refuse to run unless `APP_ENV` is `dev`**, `test` included: the suite
  must not be able to empty a real database either. `dev-reset` is one command
  rather than a chain of `migrate-down` and `seed`, so the guard runs *before*
  the drop instead of after the tables are gone.
- `dev-reset` drops the schema rather than downgrading to base, so whatever a
  half-finished branch left behind goes too, and what comes back is exactly
  what the migrations say.
- Real personal data is never copied from prod into dev. A bug that needs real
  data is reproduced with synthetic data of the same shape.

## Tests

```bash
make test                                  # or `uv run pytest` from here
make test T=tests/test_jobs_isolation.py   # one file, one case, or -k
```

Almost the whole suite runs without a database: it fakes the session, which is
enough to show what statement a query builds. **The ownership tests do not**,
because what has to be proved there is what PostgreSQL hands back when one HR
asks for another's row (T05.2).

- They use **`hr_mitra_test`** on the compose stack — never the dev database.
  `tests/database.py` creates it if it is missing and brings it to head with
  the real migrations, so the schema under test is the one that gets deployed.
- Each test runs in a transaction that is **rolled back**, so the database is
  empty again afterwards and no two tests can interfere.
- With the stack down they **skip**, naming the database and saying to run
  `make up` — `make test` stays usable without Docker. CI has to run with the
  stack up so that skipping is never how the suite passes (T27).
- Redis works the same way: logical database **1** on the compose instance
  (never `0`, which dev uses), emptied before each test, because rate-limit
  counters outlive a request and have no transaction to roll back.
- `TEST_DATABASE_URL` and `TEST_REDIS_URL` override the defaults. They are not
  `Settings` fields: they configure the test harness, not the app, and the app
  must never be able to read them.
- `committing_api()` is the exception: for behaviour that is *about* a write
  outliving the request that made it, where the rolled-back harness cannot
  help. On one shared connection the second session nests inside the first's
  savepoint and the rollback discards it; on separate connections, as in
  production, it survives. Those tests really commit, so they empty the tables
  afterwards — and they must **commit** what they arrange, or the requests run
  on another connection, see nothing, and pass for the wrong reason.
- A new owned resource gets the same test in a few lines —
  `async with two_hrs() as (mine, theirs):`, create a row through one scope,
  and show the other cannot reach it. `tests/test_jobs_isolation.py` is the
  pattern.

## Authentication

| Endpoint | Does |
| --- | --- |
| `POST /auth/register` | `{name, email, password}` → **202, whatever the outcome** |
| `POST /auth/login` | `{email, password}` → **204 with a session cookie** |
| `POST /auth/verify` | `{token}` from the verification link → 204 |
| `GET /auth/me` | The signed-in HR, or 401 |
| `POST /auth/logout` | Revokes the session **on the server**, clears the cookie, always 204 |
| `POST /jobs` | Opens a job as a draft → **201** with `Location` |
| `GET /jobs` | The caller's jobs, newest first, paginated |
| `GET /jobs/{id}` | One of the caller's jobs, or **404** |
| `PATCH /jobs/{id}` | Edits it, and moves it through its life |

Login answers with no body because who the caller is has one representation,
and it belongs to `/auth/me`. The cookie is `HttpOnly`, `Secure`,
`SameSite=Lax`, `Path=/`, and lives as long as the row behind it.

- `Secure` is not configurable. Browsers treat `localhost` as a secure context,
  so dev works without it being switched off — and a flag that can be switched
  off is one that gets switched off in production.
- **A wrong password, an unknown address and an account with no password are
  one 401 with one message** — and take the same time, because the service
  verifies against a throwaway hash when there is no real one. The time a
  request takes is an answer too.
- The password is capped at 1024 characters. Argon2 has no limit of its own, so
  that cap is what stops one request buying a lot of CPU.
- Only the token's SHA-256 is stored; see [Ownership](#ownership) for what
  happens once a request is authenticated.

### How a cookie becomes a caller

`identify_caller` in `app/features/auth/routes.py` resolves the cookie to a
session and puts the HR's id on `request.state.hr_user_id`. `CallerId` and
`CallerScope` read that one attribute, so it is the only place a cookie turns
into an identity.

- It is a **router dependency, not middleware**, so it shares the request's own
  database session rather than opening a second one, and a route needing no
  caller pays nothing. `app/main.py` applies it per router — **a router wired
  up without it has no caller and answers 401**, which is the safe way to get
  it wrong.
- It never refuses. Absent, unknown, expired and revoked cookies all just leave
  the caller unset; the endpoint decides whether that matters.
- **Signing out revokes the row**, not just the cookie. A token copied before
  sign-out is refused afterwards — the thing a stateless token could not do.

### Signing up

**202 with no body whether or not an account was created.** Telling the caller
that an address is taken is telling them who has an account here, and for a
hiring product that is who is hiring. Both paths cost the same too: the
password is hashed before the address is looked at.

- The **unique index decides**, not a look-then-insert — two signups for the
  same address at the same moment would both find it free. The conflict is
  caught inside a savepoint so it cannot poison the request.
- A taken address still leaves an `auth.signup_duplicate` row **against the
  account that owns it**, which is how its real owner can later be told.
- **Attempts are counted, not failures**: five per address per hour. A script
  working through a list of addresses never fails, so there would be nothing to
  count.
- A new account is **unverified and can still sign in** (D4). What an
  unverified account may *do* is fenced off where those actions are — T08 for
  jobs, T14 for CVs — not here.

### Verifying an address

Signing up produces a link carrying a **signed, stateless token**: the HR's id,
an expiry, and an HMAC only this server can produce. `POST /auth/verify` spends
it.

- **No table.** A token is used once, within a day, by somebody who already has
  the account — not worth a row, a write on every signup and a sweep to clean
  up after. It carries nothing secret and proves nothing on its own.
- Unknown, tampered with, expired, and **pointing at an account that has since
  been deleted** are one refusal; the holder of a bad token has nothing to do
  with the difference. That last one is checked before anything is written —
  the signature can be good and the row gone (T30, or a cleared test account),
  and the audit row's foreign key would otherwise turn a dead link into a 500.
- **Verifying twice is a 204** and keeps the first timestamp. A mail client
  that prefetches links must not turn one click into an error.
- The endpoint is **not authenticated**: holding the link is the proof being
  collected.
- `SECRET_KEY` signs them, has no default, and is at least 32 characters —
  rotating it invalidates every outstanding link, which is the point.
- The comparison is constant time (`hmac.compare_digest`). No test can see
  that; it is a review property.

### Sending it

`Mailer` in `app/features/auth/mailer.py` is the seam a real provider lands on.
The implementation chosen at startup is picked from `EMAIL_PROVIDER`, once, in
`create_app` — never with an `if` further in.

- **`log` is the only value there is.** It writes the link where a developer
  can click it and delivers nothing, which is right for dev — a message
  reaching a real inbox from a laptop would be a bug.
- **`prod_violations()` refuses to boot prod with it**, so the fake cannot
  reach a real person. There is no passing prod configuration today, and that
  is the honest state of things: a provider arrives with its own story, which
  adds the value, its credentials and the cap on what it may spend.
- The address is **not logged, even in dev**. The rule against personal data in
  logs has no dev exemption, and a dev log is the one most likely to be pasted
  into a chat.

### Confirming an address on a laptop

Signing in is refused until the address is confirmed (T06.4c), and in dev
nothing is delivered — so every account made on a laptop needs the link out of
the log. `make seed`'s two demo HRs come confirmed and need none of this.

Print the newest link and open it:

```sh
docker compose logs api --since 5m | grep auth.verification_link | tail -1 | sed 's/.*"link": "//; s/".*//'
```

Or spend it without a browser, which is what a script wants:

```sh
TOKEN=$(docker compose logs api --since 5m | grep auth.verification_link | tail -1 | sed 's/.*token=//; s/".*//')
curl -X POST http://localhost:8000/auth/verify -H 'content-type: application/json' -d "{\"token\": \"$TOKEN\"}"
```

Or skip the path entirely when the test is not about it:

```sh
docker compose exec db psql -U hr_mitra -d hr_mitra \
  -c "update hr_users set email_verified_at = now() where email = 'you@example.test';"
```

Widen `--since` for an older signup. A token lasts hours, not days, so for an
account made yesterday use **Send the link again** on the sign-in screen —
which needs no session, because being refused one is exactly when you have
none — and then read the log.

### Rate limiting

Ten **failed** attempts from one address in five minutes, counted in Redis;
the eleventh is a `429` with `Retry-After`. Checked before the password is,
so a blocked address costs no Argon2.

- **Failures only**, so an office behind one address cannot lock itself out by
  working normally — which is what lets the allowance be small enough to matter.
- **The window does not slide.** It is set on the first failure, so someone
  patient cannot hold an address blocked indefinitely.
- **It fails closed.** If Redis cannot be reached, login answers `503` rather
  than skipping the check: an attempt that cannot be counted is the attempt the
  limit exists to stop. Redis is a readiness dependency too, so an instance in
  that state leaves the load balancer instead of serving 503s for long.
- **Signup is limited by attempts, not failures** — a script working through
  a list of addresses never fails, so there would be nothing to count — and
  **how many is configuration** (`SIGNUP_MAX_ATTEMPTS`). Prod allows five an
  hour; dev allows hundreds, because of the next point: inside compose every
  request from the host shares one bucket, so one person testing the signup form
  spends the whole machine's allowance. The app refuses to boot in prod with a
  value above twenty, which would mean dev's had been deployed.
- The key is the **peer address**, never `X-Forwarded-For` — a rate-limit key
  the caller chooses is no limit. Nothing runs behind a proxy yet; when it does
  (T27.3), `client_ip()` in `app/features/auth/resource.py` is the one place to
  revisit, or every request will share one bucket. It is already visible in
  dev: inside compose the peer is the Docker bridge, so every request from the
  host arrives as the same address.

### What an HR may spend in an hour

Signing in and signing up protect the CPU. These three protect a **third
party's meter**: an upload stores files and queues model calls, a retry queues
two more, and a job description is read by a model to extract its requirements.

| Action | Per account | Per IP | Window |
| --- | --- | --- | --- |
| CV upload (a batch, not a CV) | 20 | 60 | 1 hour |
| Job description upload | 30 | 90 | 1 hour |
| Screening retry | 10 | 30 | 1 hour |

- **Both dimensions, because neither alone is a limit.** Signup is open (D10),
  so another account is free and a per-account limit is escaped by making one;
  an account can equally be driven from anywhere, so a per-IP limit alone binds
  nothing. The per-IP number is the looser of the two on purpose — it is a
  backstop against one machine driving many accounts, not the number an honest
  caller is measured by, and in dev every request shares the Docker bridge.
- **Screening retry is the one that had no bound at all.** The free allowance
  (D10) counts `applications` rows, and a retry creates none — so it was
  limited neither by the allowance nor by anything else, while each call spent
  two model calls.
- **Uploading was already bounded by the allowance**, so its limit is a bound
  on the burst rather than on the total.
- The mechanism is `app/core/rate_limit.py`, shared with the three above; each
  feature keeps its own policy beside the code it limits.

### Account lockout

Five wrong passwords for **one account** in fifteen minutes lock it for
fifteen. The per-address limit does not cover this: an attacker working through
a list of addresses spends one guess each and never trips it.

- **The count is in Redis, the lock is a column.** A count of recent mistakes
  is not a record; a lock a restart forgets is not a lock.
- **A locked account is refused in the same words as a wrong password.** Saying
  so would turn lockout into a way to ask whether an address has an account —
  lock it, and read the answer off the response.
- **Guessing at a locked account does not extend the lock**, or anyone could
  keep a real HR out indefinitely. That is the denial of service lockout is
  famous for, and the guard against it lives in `lockout.record_failure`.
- Signing in clears the count, so mistakes spread over weeks never add up.
- **The lock is written in a session of its own and committed.** The request
  that sets it is the one being refused, and the request's own session is
  rolled back — a lock recorded there would be rolled back with it. That is
  what `session_factory` in `app/core/db.py` is for, and it is for facts about
  a failure, never for ordinary work.

### The audit trail

Signing in writes to `audit_logs`: `auth.signed_in`, `auth.sign_in_failed` and
`auth.locked_out`, with the HR's id where there is one and the caller's
address.

- **Each row is written in its own session and committed**, for the same
  reason a lock is: a failed sign-in rolls its request back, and a row written
  there would go with it — losing exactly the event most worth keeping.
- **`hr_user_id` is null when the address belongs to nobody, and the address
  itself is never stored.** The cost is real: a failure against an unknown
  address says only that it happened, and from where. The reason is that this
  table is built to outlive account deletion (T30), which holds only while it
  holds nothing personal.
- **Errors are not swallowed.** A trail that quietly drops entries is worse
  than one that fails loudly, and a database that cannot take the row could not
  have served the request that caused it.
- Action names are a contract — the trail is read by matching on them, so one
  in use is never reworded.

## Jobs

`POST /jobs` is the first business endpoint, and the template the rest follow.

- **The owner comes from the session, never the body.** The route takes a
  `CallerScope`, which stamps the new row — see [Ownership](#ownership).
- **A confirmed address is required** (D4): an unverified account is somebody
  who typed an address, not somebody who has one, and everything a job leads to
  costs money or reaches a candidate. `403 EMAIL_NOT_VERIFIED`, not a 404 — the
  caller is who they say they are and needs to know what to fix.
- **A job is created as a draft.** Publishing one is a change to a job that
  exists and belongs with the endpoint that makes those.
- The pay band is checked in the request *and* by `ck_jobs_salary_range`. The
  request check names the field, so a form knows which input to highlight; the
  constraint holds for every other writer.
- Unknown fields are rejected rather than ignored — `status` is the one a
  client will try, and dropping it silently would leave them believing they had
  published something.
- Creating one writes `job.created` to `audit_logs`, naming the job, in the
  request's own transaction: the row and the record of it commit together.
### The life of a job

`DRAFT → OPEN`, `DRAFT → CLOSED`, `OPEN → CLOSED`. **Forwards only.**
Applications accumulate against an opening, so reopening one makes "which
round was this" unanswerable — reopening is a new opening.

- **An impossible move is 409; an unknown status is 422.** One is a rule, the
  other a typo, and a client handles them differently.
- **A closed job is not editable.** It is a record of what happened.
- Fields left out are unchanged; an explicit `null` clears an optional one.
  `exclude_unset` is what tells those apart, and is the whole difference
  between PATCH and PUT.
- **Publishing and closing are their own audit actions.** A trail that says
  `job.updated` when a role went live is one nobody can answer a question from.
  A job's life reads `job.created → job.published → job.updated → job.closed`.
- Everything is checked **before** anything is applied: writing an audit row
  flushes the session, so a check made afterwards is one the database reaches
  first — and a constraint violation is a 500, not the 422 the caller deserves.

### The list

`GET /jobs?status=&search=&cursor=&limit=` — newest first, 20 by default and
100 at most.

- **Keyset, not offset.** `id` is a uuid7, so it already sorts by the moment
  the row was made, and paging on it means a job created while somebody reads
  cannot shunt the next page and show them a row twice or skip one.
- `nextCursor` is null on the last page. There is no total: counting every row
  to render twenty is work nobody reads.
- **The ceiling is the point of the limit.** Without it `?limit=100000` is a
  way to ask the database for everything at once.
- `search` matches the title, case-insensitively and **literally** — a title
  containing `%` is searched for, not treated as a pattern by whoever typed it.

- **Another HR's job is a 404, exactly as one that never existed.** The scope
  returns nothing either way, and a 403 would confirm the id is real — turning
  the detail endpoint into a way to ask which ids exist. Reading needs a caller
  but not a confirmed address: the fence is on what a job leads to, not on
  looking at one you already own.

## Logging

Logs are JSON, one event per line, on stdout. `LOG_LEVEL` sets the level
(default `INFO`). Uvicorn's own messages go through the same format.

```python
logger = logging.getLogger(__name__)
logger.info("cv batch queued", extra={"event": "cv_batch.queued", "jobId": job.id, "files": 12})
```

- Use the standard `logging` module, never `print`. Keep `msg` constant and put
  variable data in `extra`; each key becomes a top-level field.
- Every request gets a trace ID — taken from a valid W3C `traceparent` header,
  otherwise generated. It is added to every log line written during the request
  as `traceId` and returned in the `X-Trace-Id` response header.
- One access line per request (`event: "http.request"`) with the method, route
  template, status and `durationMs`. `route` is `null` when no API route matched
  (404s, the docs pages). Health probes are not logged. URLs, query strings, headers and bodies are never
  logged.
- **Never log secrets or personal data** (names, emails, phone numbers, CV text,
  transcripts, salary). Log IDs instead. Fields whose name contains `password`,
  `secret`, `token`, `authorization`, `cookie` or `api_key` are replaced with
  `[REDACTED]` — a safety net, not a licence.

## Errors

Every error response has one shape — [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)
problem details (`application/problem+json`) plus `code`, `errors` and `traceId`:

```json
{
  "type": "about:blank",
  "title": "Conflict",
  "status": 409,
  "detail": "This job is already closed.",
  "instance": "/jobs/j_1/close",
  "code": "JOB_CLOSED",
  "traceId": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

- **Expected failures**: raise a subclass of `AppError` from `app/core/errors.py`
  (`NotFoundError`, `ConflictError`, `ForbiddenError`, `UnauthenticatedError`,
  `UnprocessableError`). Do not build error responses in route handlers and do
  not raise `HTTPException`. `detail` is shown to the client, so write it for the
  user. Clients branch on `code`, never on the text: pass a specific
  `code="JOB_CLOSED"` when the default is too coarse, and never rename one in use.
- **Invalid requests** (schema validation) become a 422 with
  `errors: [{"field", "message"}]`. The rejected input is never echoed back.
- **The published schema says so too.** FastAPI documents a 422 as its own
  `HTTPValidationError` over `application/json` and says nothing about the
  other ways an endpoint refuses — neither of which this API does. Routes
  declare `responses=problems(401, 403, …)` from `app/core/openapi.py`, and
  `create_app` rewrites the media type to `application/problem+json`, which
  `responses=` alone cannot set. A schema describing a body the server never
  sends is worse than none: a client generated from it compiles, then breaks
  on the first 401.
- **Bugs**: do not catch what you cannot handle. Anything unhandled is logged
  once, with its stack and trace ID, and the client gets a generic 500 that
  reveals nothing. Do not log an error and re-raise it.

## Database

PostgreSQL 16 through SQLAlchemy 2 (async, `asyncpg`). `DATABASE_URL` is
required and must use the `postgresql+asyncpg` driver — a plain `postgresql://`
URL would work right up to the first query, then block the event loop, so
startup refuses it.

**One session per request, committed or rolled back in one place.** A route
handler depends on `CallerScope` rather than on the session, and hands that to
the repository; nothing below the route commits — the request either lands
whole or not at all:

```python
# features/jobs/routes.py
from app.core.ownership import CallerScope


@router.post("/jobs", status_code=201)
async def create_job(scope: CallerScope, body: NewJob) -> JobResponse:
    # Committed once the handler returns; on any error, rolled back.
    return JobResponse.of(await service.create_job(scope, body.title))


# features/jobs/repository.py
async def insert(scope: Scope, *, title: str) -> Job:
    return await scope.insert(Job(title=title))  # owner stamped by the scope
```

The pool is deliberately small (5, plus 5 overflow): every instance keeps its
own, and Cloud SQL caps the total. Connections time out after 5 seconds, and
the **server** cancels any statement running longer than 10 seconds, so a
runaway query cannot hold a connection open once the client has given up.
`pool_pre_ping` means a connection dropped by Cloud SQL is replaced rather than
failing a request — readiness recovers on its own after a database restart.

### Ownership

The tenant is the HR (D10), so "may I?" is "is this row mine?". That check is
not something a query remembers — it is applied by `Scope` in
`app/core/ownership.py`, which is a session bound to one `hr_user_id`:

- A table whose rows belong to an HR carries the `Owned` mixin from
  `app/core/db.py`, which is where `hr_user_id` is declared.
- `scope.first(Job, Job.title == title)` builds the statement itself and adds
  the owner filter. It takes a model and criteria rather than a statement, so
  there is no way to hand it a query that lacks one, and it keeps the session
  private so there is nothing else to run a query with.
- `scope.insert(row)` stamps the caller's `hr_user_id` over whatever the row
  carried, which is why no repository function takes an owner argument and no
  request body can choose one.
- A missing row and another HR's row are the same answer — `None`, and 404
  above it. A 403 would confirm the row exists.
- A command or worker has no request, so it builds a `Scope` directly
  (`app/seed.py`) and answers "on whose behalf?" the same way an endpoint does.

`request.state.hr_user_id` is what `CallerScope` reads, and **T06.2 is what
sets it**. Until then nothing can be authenticated and every scoped endpoint
answers 401 — there are none yet; the first arrive with T08.

## Migrations

```bash
make migrate-up                            # upgrade head, from the repo root
make migrate-down                          # roll back the last migration
uv run alembic revision --autogenerate -m "add jobs"
uv run alembic upgrade head --sql          # print the DDL instead of running it
```

- **The app never migrates on start.** Several instances booting at once would
  race, and one bad migration would stop all of them from starting. Migrations
  are an explicit command, and a deployed environment runs them as their own
  release step — which is why `alembic/` ships inside the image.
- `alembic/env.py` reads `DATABASE_URL` through `Settings`, so the connection
  string is configured in one place and none is committed in `alembic.ini`.
- New revisions are formatted and linted by ruff automatically. Read every
  autogenerated one line by line before committing it — autogenerate happily
  emits drops, renames-as-drop-and-add and blocking index builds.
- Every migration goes through `/review-db-change` and needs a `downgrade()`
  that works: up → down → up on an empty database is the minimum bar.
- A table only reaches a migration if its model has been imported, so a new
  feature must be added to `app/features/__init__.py`. Autogenerate does not
  warn about a model it never saw — it silently generates nothing.

## Features and models

Backend code is **feature-first**: one folder per feature holding whichever of
`routes.py`, `resource.py`, `service.py`, `repository.py` and `model.py` it
needs, a request travelling down that path and never back up, and another
feature reached through its service alone — the rule is
[`backend-layering.md`](../.claude/skills/engineering-standards/references/backend-layering.md).
Today every feature has only a model, because there are no endpoints yet.

The tables are drawn in [`docs/database-schema.md`](../docs/database-schema.md).
What the code adds: `uuid7()` primary keys from `app/core/db.py`, `hr_user_id`
on every owned table through the `Owned` mixin (D10, see
[Ownership](#ownership)), enumerations as `CHECK` constraints with their
values in a `StrEnum` beside the column, and constraint names from a convention
on `Base.metadata` so a `downgrade()` can name what it drops.

## Health and shutdown

| Endpoint            | Answers                         | Use it for                       |
| ------------------- | ------------------------------- | -------------------------------- |
| `GET /health/live`  | Is the process responsive?      | Liveness probe (restart on fail) |
| `GET /health/ready` | Can this instance take traffic? | Readiness probe, compose health  |

- **Liveness checks no dependencies**, on purpose: if it checked the database, a
  database blip would restart every instance at once.
- **Readiness** runs the registered checks concurrently, each with a 2 second
  timeout, and returns `503` when any fails. The response names the failed
  check and nothing else; the reason is logged as a warning. Register a check
  for a dependency the API cannot serve without:

  ```python
  add_readiness_check(app, "database", ping_database)  # async; raises when unusable
  ```

  The database is registered this way in `create_app`, so `/health/ready`
  answers 503 while PostgreSQL is unreachable and recovers on its own when it
  returns.

- Health requests are left out of the access log and must stay free of auth.

`python -m app` runs the server the way production needs it: listening on
`HOST`/`PORT`, uvicorn's access log off (ours replaces it) and a bounded
graceful shutdown. On `SIGTERM` the server stops accepting connections, lets
in-flight requests finish for up to 25 seconds, then runs the shutdown hook in
`app/main.py` (`lifespan`), which disposes the database pool, and exits.
Run directly, the exit status is 143: uvicorn re-raises the signal once it has
shut down cleanly. **In the container it is 0**, because PID 1 gets no default
signal dispositions, so that re-raise does nothing and Python exits normally.
Both are a clean stop — look at the logs, not the status, to tell a drained
shutdown from a killed one.

## Container

```bash
docker build -t hr-mitra-backend .
docker run --rm -p 8000:8000 hr-mitra-backend        # http://localhost:8000/health/live
```

A multi-stage build: `uv sync --frozen --no-dev` resolves the virtualenv in a
build stage, and the final image gets only the interpreter, that virtualenv and
`app/` — no uv, no ruff, mypy or pytest, no tests, no `pyproject.toml`.

- Both base images are pinned by tag **and digest**. Bump them together with
  `uv.lock`; a digest is the only reproducible reference.
- Runs as UID/GID `10001`, with the application files owned by root, so the app
  cannot rewrite its own code. It needs nothing writable either — it runs under
  `docker run --read-only` with no `tmpfs` mount.
- `HOST=0.0.0.0` and `PORT=8000` are baked in as the container defaults;
  everything else still comes from the environment, and an invalid value stops
  the boot with a message naming the variable.
- `HEALTHCHECK` polls `/health/live` with `urllib`, so the image needs no curl.
  It checks liveness only — never dependencies — so a slow database cannot
  restart every instance at once. Orchestrator probes supersede it.
- `CMD` is exec form, so `python` is PID 1 and `SIGTERM` reaches it directly.
  The 25 second drain above is longer than `docker stop`'s default 10 second
  timeout: give the container `--time 30` (or compose's `stop_grace_period`) if
  you want a long request to finish.
