# HR Mitra — High-Level Design

A short tour of how the pieces fit together. For the details, follow the links
at the bottom.

## What it does

An independent HR signs up, posts a job, and drops in a pile of CVs. HR Mitra
reads each CV against the job's requirements and tells the HR who looks worth a
call. Later, the AI makes that first phone screen too.

## The big picture

```mermaid
flowchart TD
    browser["Browser<br/>(React app)"] --> web["web<br/>nginx: serves the app,<br/>proxies /api"]
    web --> api["api<br/>FastAPI"]
    api --> db[("PostgreSQL<br/>source of truth")]
    api --> store[("Object storage<br/>CV and JD files")]
    api -- queues tasks --> redis[("Redis<br/>task queue, rate limits")]
    scheduler["scheduler<br/>retries, nightly purge"] --> redis
    redis --> worker["worker"]
    worker --> openai["OpenAI<br/>read JD, read CV, match"]
    worker --> db
    worker --> store
```

Four of our own processes, all but `web` built from the same backend image:

- **web** — nginx serving the built frontend. It also forwards `/api` to the
  API, so the browser only ever talks to one origin. That's what keeps the
  session cookie working.
- **api** — answers HTTP requests. Anything slow (anything that calls the
  model) is not done here; it writes a row and drops a task on the queue.
- **worker** — picks tasks off the queue and does the slow work.
- **scheduler** — puts delayed retries and the nightly data purge back on the
  queue at the right time.

## The main flow: screening a CV

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant Q as Redis queue
    participant W as worker
    participant AI as OpenAI
    participant DB as PostgreSQL

    HR->>API: Upload CVs
    API->>DB: applications row (pending)
    API->>Q: Queue screening task
    Q->>W: Pick up task
    W->>AI: Extract candidate, match requirements
    W->>DB: cv_screenings row, decision
    HR->>API: Poll status
    API-->>HR: Decision
```

1. The HR starts a job from its description alone (a file or a few typed
   lines). The worker reads it once, in the background, and that one model
   call gives both the requirements and the job's form fields (title, pay,
   city and so on). The HR checks the form and saves it; from then on the form
   wins over the JD, written into the requirements in code, not by another
   model call.
2. The HR uploads CVs. Each file goes to object storage, and an `applications`
   row is created in the pending state.
3. The API queues a task. The worker extracts the text, works out who the
   candidate is, and matches them against the requirements.
4. The result is saved as a `cv_screenings` row and the application moves to a
   decision. The frontend polls and the HR sees the status change.

If something fails, the task is retried with backoff. Redis only holds the
nudge, never the data — if Redis is lost, the rows in Postgres are still there
and can be re-queued.

## Backend shape

One folder per feature (`auth`, `jobs`, `applications`, `cv_screenings`,
`audit_logs`, `retention`, …), each layered the same way:

```
routes → resource → service → repository → model
```

Shared plumbing (config, db, queue, storage, LLM client, logging, metrics)
lives in `backend/app/core`.

## Data

Postgres holds everything that matters: HR users, sessions, jobs, applications,
screenings, audit logs, and later calls. Every row belongs to one HR, and every
query is scoped to that HR. Files live in a private bucket. Candidate data is
purged on a schedule.

## Outside services

| Service | Used for |
| --- | --- |
| OpenAI | Reading JDs and CVs, matching (with `store=False`) |
| Google Cloud Storage | CV and JD files |
| Resend | Confirmation and owner sign-in codes (prod only — dev just logs them) |
| Sentry | Crash reports |
| Telephony provider | AI phone screens — not built yet |

## Environments

Two, **dev** and **prod**, sharing nothing. Dev is the Docker Compose stack on
your machine (`make up`), with a fake GCS server and the real LLM
(gpt-5.4-mini) on a low-limit key; there is no deployed dev. Prod is the same
stack with prod settings on one VM, not provisioned yet.

## More detail

- [How screening decides](how-screening-decides.md) — rules vs LLM, PASS / REVIEW / REJECT
- [Architecture in detail](architecture-detailed.md) — LLM calls, concurrency, cost, dev vs prod
- [Plans, credits and limits](plans-and-credits.md): Free and Pay As You Scan, how usage is counted, how the limits hold
- [Payments with Dodo Payments](payments-dodo.md): buying credits, confirming a payment (signed webhook, sweep), security, fees, what must happen before go-live
- [Pricing and what we offer](pricing-and-offer.md): prices in India and abroad, the free plan, packs, competitors, decisions open
- [The AI phone screen](voice-interview.md): the call, how it is judged, busy candidates, expiry, scale
- [Environments](environments.md)
- [Database schema](database-schema.md)
- [Where data goes](data-processing.md)
