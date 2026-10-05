# HR Mitra: Environments

Two environments, **dev** and **prod**, running the same code with different
configuration. **Dev is the compose stack on your machine and nothing else**:
there is no deployed dev and no staging, to save money until there is real
usage ([cost reduction plan](../.claude/docs/cost-reduction-plan.md),
2026-09-27). Nothing is shared between the two: not the database, Redis, the
storage bucket, the secrets, nor any provider account.

The point of having dev at all is that **almost all testing happens there and
prod stays clean**. Prod holds real HRs and real candidates from the first
pilot day, and a candidate's CV and phone number are not test data.

## What exists today

Be clear about this before reading further:

| | Status |
| --- | --- |
| **dev** | The compose stack on your machine (`make up`), `APP_ENV=dev`. Exists, and is the only dev there will be. |
| **prod** | **One VM** (e2-small, Mumbai) running `compose.prod.yaml` behind Caddy, set up and deployed by [`deploy-prod.md`](deploy-prod.md). The pilot runs here. |

A deployed dev on GCP (T27.2) was planned and **dropped**. Test locally, then
deploy to prod. Everything below describes the model both environments follow;
where something is not built yet, it says so. What prod still needs is tracked
in [production readiness](../.claude/docs/production-readiness.md).

## What lives where

| | **dev** | **prod** |
| --- | --- | --- |
| Where | Your machine, `make up` | One VM, `compose.prod.yaml`, deployed with `ops/prod/deploy.sh` ([`deploy-prod.md`](deploy-prod.md)) |
| Purpose | Development, manual testing, demos, trying prompts and providers | Real HRs and real candidates |
| Data | Seeded demo HRs, jobs and synthetic CVs. Wiped and rebuilt with one command | Real data only. No seed data, no test accounts, no reset command |
| Database | Its own: `hr_mitra` in the local stack | PostgreSQL in a container on the VM, its own credentials and a least-privilege user, nightly `pg_dump` to GCS. Cloud SQL is the first thing to move to when revenue allows |
| Redis | Its own. Rate-limit counters (T06.3) and the task queue (T11.1) | Redis in a container on the VM |
| Object storage | Its own. A `fake-gcs-server` container, holding the uploaded JDs (T09) | Its own private GCS bucket |
| LLM | OpenAI `gpt-5.4-mini`, the same as prod, on a key with a low spend cap. The fake client is for the test suite only | OpenAI `gpt-5.4-mini` |
| Email | **Sends nothing, ever.** `EMAIL_PROVIDER=log` writes each code (confirmation, owner sign-in) to the API's log; compose hardcodes it and there is no key — T34 | Resend, from `send.hrmitra.online`. The only environment that sends |
| Telephony | Provider sandbox; calls only to an allow-list of team numbers — T22 | Verified HR numbers, real candidates |
| Secrets | Local values in `.env`, safe to read | A root-only env file on the VM, never in the repo |
| Safety | Debug helpers allowed; DEV badge in the UI | Debug off; destructive commands refuse to run; refuses to boot with dev-style config |

## One origin, and why

**The browser talks to one host.** The web image's nginx serves the app and
proxies `/api` to the API, stripping the prefix, so the application keeps its
own paths and knows nothing about where it is mounted.

That is not a deployment convenience — it is what makes signing in work. Two
domains are two *sites*, and a `SameSite=Lax` cookie **is not sent on a
cross-site `fetch` at all**: auth would have worked in dev, where
`localhost:13000` and `localhost:8000` are the same site, and failed in prod
(D11).

The alternative — `SameSite=None; Secure`, defended by the CORS allow-list —
was rejected on measurement. Four endpoints never trigger a preflight, so the
allow-list never runs for them:

| Endpoint | Why there is no preflight |
| --- | --- |
| `POST /jobs/{id}/applications` | `multipart/form-data` is a *simple* content type |
| `POST /jobs/drafts` | the same (2026-10-05, a JD-first draft) |
| `POST /applications/{id}/screening/retry` | takes no body, so a plain form POST reaches it |
| `POST /auth/logout` | the same |

**`npm run dev` takes the same path.** Vite proxies `/api` to the API exactly as
nginx does, so the URL the browser uses is identical in both and the dev server
cannot be the only place something works.

**A proxy changes who a request is from.** Every request now reaches the API
from nginx, so `client_ip()` reads `X-Real-IP` — but only when the peer is
inside `TRUSTED_PROXY_CIDRS`, because a header from anywhere else is whatever
the caller typed. Unset means no header is believed. In the local stack the web
container holds a fixed address for exactly this reason: a whole private range
would also cover the host, and a forged header sent to the published API port
would then be taken at its word. That was measured, not assumed.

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
- **The frontend does not use Vite's `import.meta.env.PROD`.** The `web` image
  is a production *build* in both environments, the local stack included, so
  `PROD` is true in both and cannot tell them apart. Compose passes
  `VITE_APP_ENV=dev` as a Docker build argument.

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
make links        # where everything is listening
```

The app is then on <http://localhost:13000>, and **the API is under `/api` on
that same origin** — one site, which is what keeps the session cookie working
(see *One origin, and why* above). Its own port, <http://localhost:8000>, stays
published for `curl` and the tests. The UI carries a **DEV** badge next to the
product name — on the login page, the sidebar and the mobile top bar.

| Command | What it does |
| --- | --- |
| `make up` / `make down` | Start and stop the stack |
| `make links` | The addresses it is serving on |
| `make logs` | Follow it, one pane per container |
| `make db` | A psql shell on the dev database |
| `make migrate-up` / `make migrate-down` | Apply / roll back one migration |
| `make seed` | Add the demo data, idempotently |
| `make dev-reset` | Drop the schema, migrate, add the owner, restart the stack |
| `make test` | The test suite; `T=<file>` or `T=<file>::<test>` narrows it |

### Resetting dev

```bash
make dev-reset
```

Drops the schema and migrates — dev rebuilt from nothing, and **empty but for
the owner**: `admin@email.com` / `Admin@12345`, verified and on dev's
`OWNER_EMAILS`, so the owner dashboard at `/admin` works at once (D19). No demo
HR, no demo openings. **Signing in as an owner takes a second step** (D22): a
six-digit code, which dev writes to the API log rather than emailing — find the
`sign-in code not sent` line in `make logs`. Sign up through the product for
anything else, which is the only way to know signup works; `make seed` is still there when the demo data is
what you want. It drops the schema rather than downgrading to base, so whatever
a half-finished branch left behind goes too and what comes back is exactly what
the migrations say.

It is **one command rather than a chain** on purpose: chaining `migrate-down`,
`migrate-up` and `seed` would drop the schema before anything had checked which
database it was talking to.

It then **restarts the api, worker and scheduler**, and that step is not
cosmetic. Each of them holds a pool of Postgres connections whose prepared
statements are keyed to the tables that were just dropped, so the first request
to reuse one fails with `InvalidCachedStatementError` — most visibly as a 500
on the code you just pulled out of the logs, which then works when you submit
it again. SQLAlchemy clears the cache in response to that error, so it
heals itself and reads like a flake. A fresh process never has it.

`make down` keeps the volumes, so data survives a stop. `docker compose down -v`
throws the volumes away, which is heavier than `dev-reset` and rarely what you
want.

## The two rules

### Test in dev, not in prod

Prod only ever receives a build that is already running and verified on the
local stack; with no deployed dev, that is the whole of the testing before a
deploy (T27.3 makes this the deploy path). Trying a prompt, a provider, a migration or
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
`app/core/config.py` is the list — read it there rather than from a copy here,
which is what it is for. It covers `DOCS_ENABLED`, `LOG_LEVEL=DEBUG`, a missing
`SENTRY_DSN`, `GIT_SHA` or `METRICS_TOKEN` (a blank or short token counts as
missing), dev's `SECRET_KEY`, a `PUBLIC_BASE_URL` or `CORS_ALLOWED_ORIGINS`
entry that is not https, a `TRUSTED_PROXY_CIDRS` that is empty or trusts every
address, a signup limit that is not one, and the three providers that have a
fake: `EMAIL_PROVIDER=log`, `LLM_PROVIDER=fake`
and `STORAGE_SIGNER=dev-key` (prod's is `iam`, which also needs
`STORAGE_SIGNING_ACCOUNT`). The process exits non-zero, so an orchestrator
sees a failed revision and the previous one keeps serving — which is why
refusing is safer than starting.

**It will not run the dev-only commands.** `make seed` and `make dev-reset` go
through `require_dev()` and refuse unless `APP_ENV` is exactly `dev`:

```
$ APP_ENV=prod make dev-reset
Refusing to run dev-reset — it rebuilds data from nothing, and APP_ENV is prod, not dev
```

One thing the guard **cannot** catch: `APP_ENV=dev` with a `DATABASE_URL`
pointing at a real database. `dev-reset` logs the host it is about to empty
before it does anything — read that line.

## Sending email

**Prod is the only environment that sends.** Dev writes each code to the API's
log and has no key at all — `EMAIL_PROVIDER: log` is hardcoded in
`compose.yaml`, not a default anyone can override. That is step 3 of the
checklist below taken as far as it goes: the dev implementation needs no
network and no account, so there is nothing to misconfigure and no credential
on a laptop. The distance between a sandbox address and a real person's is one
typo, and this is the one provider where that typo is not recoverable.

**Prod sends through Resend** (D15), from the verified domain
**`send.hrmitra.online`** — a subdomain rather than the root, for two reasons:
Resend's records never collide with the mailbox provider on `hrmitra.online`,
and a bad stretch of transactional mail cannot spend the root domain's
reputation.

### The DNS that makes it deliverable

| Record | Name | Points at |
| --- | --- | --- |
| DKIM (TXT) | `resend._domainkey.send.hrmitra.online` | the public key Resend signs with |
| Return path (CNAME) | `send.send.hrmitra.online` | `send.forge.rmta.net` |
| DMARC (TXT) | `_dmarc.hrmitra.online` | `v=DMARC1; p=none` |

The doubled `send.send` is correct, not a typo: Resend prefixes its own `send.`
onto the domain it was given, which is already a subdomain.

**SPF and DKIM come from Resend's own records; DMARC does not** — it is set on
the root, which covers every subdomain. `p=none` reports without quarantining,
which is the right place to start: tightening it before anyone can see what is
failing turns a deliverability question into an outage.

To check the records are still what they should be:

```bash
dig +short TXT   resend._domainkey.send.hrmitra.online
dig +short CNAME send.send.hrmitra.online
dig +short TXT   _dmarc.hrmitra.online
```

### What it may spend

The free tier is **3,000 emails a month and 100 a day**. The daily cap is the
one that bites: a launch day of more than about fifty signups reaches it, and
past it nobody can verify an address until the next day. Moving to Pro is a
billing change, not a code change.

### When a send fails

Two different answers, because the cost is different:

- **Signing up keeps the account.** The failure is a log line
  (`auth.verification_email_failed`) and `emails_total{outcome}`; the caller
  still gets its 202. The HR signs in unverified and uses the resend banner.
- **`POST /auth/resend-verification` answers 503** and rolls back. There is
  nothing else that request was for, so a 202 would promise a code that is not
  coming.

An unverified account can sign in but cannot create a job, upload a JD, upload
CVs or retry a screening — each answers 403 `EMAIL_NOT_VERIFIED`. So a spell of
failed sends does not lose accounts; it stalls them until a code arrives.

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
   prod reads its credentials from the root-only env file on the VM.
7. **Separate accounts, projects and buckets per environment.** Sharing one
   provider account between dev and prod re-couples what this whole document
   exists to keep apart.
8. **Add its row to the table at the top of this file**, so the next person can
   see what dev uses without reading the code.

## Related

- [`data-processing.md`](data-processing.md) — the four companies that process
  data on this product's behalf, and what each of them keeps
- [`backend/README.md`](../backend/README.md) — configuration, the prod guards,
  migrations, dev data
- [`frontend/README.md`](../frontend/README.md) — `VITE_APP_ENV` and the DEV
  badge
- [`database-schema.md`](database-schema.md) — the tables, and which columns
  hold personal data
