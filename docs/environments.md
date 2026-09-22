# HR Mitra — Environments

Two environments, **dev** and **prod**, running the same code with different
configuration. No staging (D9). Nothing is shared between them: not the
database, Redis, the storage bucket, the secrets, nor any provider account.

The point of having dev at all is that **almost all testing happens there and
prod stays clean**. Prod holds real HRs and real candidates from the first
pilot day, and a candidate's CV and phone number are not test data.

## What exists today

Be clear about this before reading further:

| | Status |
| --- | --- |
| **dev, locally** | The compose stack on your machine. This is the only environment that exists. |
| **dev, on GCP** | Not provisioned. Arrives with **T27.2**. |
| **prod, on GCP** | Not provisioned. Arrives with **T27.3**. The pilot runs here. |

So today "deploy to dev" means `make up`. Everything below describes the model
both environments follow; where something is not built yet, it says so.

## What lives where

| | **dev** | **prod** |
| --- | --- | --- |
| Purpose | Development, manual testing, demos, trying prompts and providers | Real HRs and real candidates |
| Data | Seeded demo HRs, jobs and synthetic CVs. Wiped and rebuilt with one command | Real data only. No seed data, no test accounts, no reset command |
| Database | Its own: `hr_mitra` in the local stack, later its own Cloud SQL instance | Separate instance and credentials, least-privilege user |
| Redis | Its own. Rate-limit counters (T06.3) and the task queue (T11.1) | Its own Memorystore instance |
| Object storage | Its own. A `fake-gcs-server` container, holding the uploaded JDs (T09) | Its own private GCS bucket |
| LLM | Fake client by default; a real key with a low spend cap when prompt work needs it — T12 | Real provider |
| Telephony | Provider sandbox; calls only to an allow-list of team numbers — T22 | Verified HR numbers, real candidates |
| Secrets | Local values in `.env`, safe to read | Secret Manager. Nothing real is ever in a file |
| Safety | Debug helpers allowed; DEV badge in the UI | Debug off; destructive commands refuse to run; refuses to boot with dev-style config |

## How the environment is chosen

One setting decides, on each side:

| | Backend | Frontend |
| --- | --- | --- |
| Variable | `APP_ENV` | `VITE_APP_ENV` |
| Values | `dev`, `prod`, `test` | `dev`, `prod` |
| Read by | `app/core/config.py` | `src/lib/env.ts` |
| Default | `prod` | `prod` |

**Both default to `prod`, the strict one.** An environment that forgets to say
what it is gets the guards rather than escaping them, and the backend's startup
log line names the environment so the mistake is visible in the first line of
the log.

Two things follow that are easy to get wrong:

- **No `if env == "dev"` in business code.** Environments differ by the values
  they are given and by which provider implementation is wired in at startup.
  A service that asks which environment it is in has a branch that only one
  environment ever tests.
- **The frontend does not use Vite's `import.meta.env.PROD`.** Every deployed
  environment is a production *build*, dev included, so `PROD` is true in both
  and cannot tell them apart. A dev build passes `VITE_APP_ENV=dev` as a Docker
  build argument.

`test` is not a deployment. It is the mode the automated suite runs under, and
it is refused by the dev-only commands for the same reason prod is.

Most of the suite reaches no database at all. The ownership tests (T05.2) do,
and they use **`hr_mitra_test`** on the dev stack's PostgreSQL — a separate
database from `hr_mitra`, created and migrated on first use, with every test
rolled back so it stays empty. Dev data is never what a test reads, and a test
can never disturb what you are looking at in the UI. With the stack down those
tests skip, naming the database and telling you to run `make up`.

## Working in dev

```bash
make install      # once: backend and frontend dependencies, plus commit hooks
make up           # the whole stack, waits until every service is healthy
make migrate-up   # apply migrations
make seed         # demo HRs and jobs; safe to run repeatedly
```

The app is then on <http://localhost:13000>, the API on
<http://localhost:8000>, and the UI carries a **DEV** badge next to the product
name — on the login page, the sidebar and the mobile top bar.

| Command | What it does |
| --- | --- |
| `make up` / `make down` / `make logs` | Start, stop, follow the stack |
| `make db` | A psql shell on the dev database |
| `make migrate-up` / `make migrate-down` | Apply / roll back one migration |
| `make seed` | Add the demo data, idempotently |
| `make dev-reset` | Drop the schema, migrate, seed |
| `make test` | The test suite; `T=<file>` or `T=<file>::<test>` narrows it |

### Resetting dev

```bash
make dev-reset
```

Drops the schema, migrates and seeds — dev rebuilt from nothing. It drops the
schema rather than downgrading to base, so whatever a half-finished branch left
behind goes too and what comes back is exactly what the migrations say.

It is **one command rather than a chain** on purpose: chaining `migrate-down`,
`migrate-up` and `seed` would drop the schema before anything had checked which
database it was talking to.

`make down` keeps the volumes, so data survives a stop. `docker compose down -v`
throws the volumes away, which is heavier than `dev-reset` and rarely what you
want.

## The two rules

### Test in dev, not in prod

Prod only ever receives a build that is already running and verified in dev
(T27.3 makes this the deploy path). Trying a prompt, a provider, a migration or
a "quick check" against prod is how a pilot customer finds your bug first.

### Real data never leaves prod

**No prod data is ever copied into dev**, not to a database, not to a laptop,
not to a scratch file. A bug that needs real data is reproduced with **synthetic
data of the same shape** — the seed is there to be extended for exactly this.

This is not only a privacy rule, though it is that: candidate CVs, phone
numbers, call recordings and transcripts are other people's personal data, and
dev has weaker access control by design. It is also what keeps dev wipeable. An
environment holding one real CV can no longer be dropped without thinking.

If you cannot reproduce a bug without real data, the missing thing is usually a
log line or a field in `audit_logs`, not a copy of the row.

## What prod refuses

Two guards, both refusing loudly rather than continuing:

**It will not boot** with a dev convenience left on. `prod_violations()` in
`app/core/config.py` is the list; today it holds `DOCS_ENABLED` and
`LOG_LEVEL=DEBUG`. The process exits non-zero, so an orchestrator sees a failed
revision and the previous one keeps serving — which is why refusing is safer
than starting.

**It will not run the dev-only commands.** `make seed` and `make dev-reset` go
through `require_dev()` and refuse unless `APP_ENV` is exactly `dev`:

```
$ APP_ENV=prod make dev-reset
Refusing to run dev-reset — it rebuilds data from nothing, and APP_ENV is prod, not dev
```

One thing the guard **cannot** catch: `APP_ENV=dev` with a `DATABASE_URL`
pointing at a real database. `dev-reset` logs the host it is about to empty
before it does anything — read that line.

## Checklist: adding an external provider

Storage (T09), the LLM (T12) and telephony (T21/T22) each bring a third party
that costs money, holds personal data, or calls a real phone. **A story that
adds one ships its dev mode in the same story** — never "the real client now,
the sandbox later", because there is no safe way to develop in between.

1. **Put it behind an interface owned by the feature that uses it**, with one
   implementation per environment: a fake or sandbox client for dev and tests,
   the real client for prod.
2. **Wire the choice at startup, from configuration.** `create_app` picks the
   implementation; nothing below it knows which one it got. No `if env == …` in
   a service.
3. **The dev implementation needs no network and no account** where that is
   possible (the LLM fake client, T12). Where a real sandbox is unavoidable
   (telephony), it uses sandbox credentials and an **allow-list of team
   numbers**, so a bug cannot dial a stranger.
4. **Add a line to `prod_violations()`** so prod refuses to boot with the fake
   or sandbox client configured. This is the guard that makes the rest safe to
   be relaxed about.
5. **Cap what it can spend.** A real key in dev (for prompt work) gets its own
   key with a low spend cap, never the prod key.
6. **Document every new variable** in `backend/.env.dev.example` *and*
   `backend/.env.prod.example`, with a dummy value. Never commit a real one;
   prod reads its credentials from Secret Manager.
7. **Separate accounts, projects and buckets per environment.** Sharing one
   provider account between dev and prod re-couples what this whole document
   exists to keep apart.
8. **Add its row to the table at the top of this file**, so the next person can
   see what dev uses without reading the code.

## Related

- [`backend/README.md`](../backend/README.md) — configuration, the prod guards,
  migrations, dev data
- [`frontend/README.md`](../frontend/README.md) — `VITE_APP_ENV` and the DEV
  badge
- [`database-schema.md`](database-schema.md) — the tables, and which columns
  hold personal data
