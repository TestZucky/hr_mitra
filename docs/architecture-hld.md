# HR Mitra — High-Level Design

A short tour of how the pieces fit together. For the details, follow the links
at the bottom.

## What it does

An independent HR signs up, posts a job, and drops in a pile of CVs. HR Mitra
reads each CV against the job's requirements and tells the HR who looks worth a
call. Later, the AI makes that first phone screen too.

## The big picture

```
            Browser (React app)
                   │
                   ▼
        ┌──────── web (nginx) ────────┐
        │  serves the app             │
        │  proxies /api → api         │
        └──────────────┬──────────────┘
                       ▼
                api (FastAPI) ──────────► PostgreSQL   (the source of truth)
                       │   │
                       │   └────────────► Object storage (CV and JD files)
                       ▼
                Redis (task queue, rate limits)
                   ▲           │
      scheduler ───┘           ▼
    (retries, nightly     worker ──────► OpenAI (read the JD, read the CV, match)
     purge)                    │
                               └──────► PostgreSQL / object storage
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

1. The HR creates a job. The worker pulls the requirements out of the job
   description in the background.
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
| Resend | Email verification (prod only — dev just logs the link) |
| Sentry | Crash reports |
| Telephony provider | AI phone screens — not built yet |

## Environments

Two, **dev** and **prod**, sharing nothing. Locally, dev is the Docker Compose
stack (`make up`), with a fake GCS server and a fake LLM by default. Both GCP
environments are still to be provisioned.

## More detail

- [Environments](environments.md)
- [Database schema](database-schema.md)
- [Where data goes](data-processing.md)
