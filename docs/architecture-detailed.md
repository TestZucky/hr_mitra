# HR Mitra — Architecture in Detail

The [high-level design](architecture-hld.md) is the short version. This one
goes a level down: where the model is called and where plain code decides, how
much runs at once, what a CV costs, and how dev and prod differ.

## Prod

Prod is **one VM** on GCP (e2-medium, Mumbai) running the compose stack with
prod settings, to save money until there is real usage
([cost reduction plan](../.claude/docs/cost-reduction-plan.md)). **It is not
provisioned yet** (T27.3), so this is the target, not something running today.
There is no deployed dev: dev is the local stack below.

```mermaid
flowchart LR
    hr(["HR in a browser"])

    subgraph vm["One VM (prod), docker compose"]
        web["web<br/>nginx + React bundle"]
        api["api<br/>FastAPI, 1 process"]
        worker["worker<br/>taskiq, 4 tasks at once"]
        scheduler["scheduler<br/>exactly one"]
        sql[("postgres:16")]
        redis[("redis:7")]
        secrets["root-only env file"]
    end

    gcs[("GCS bucket<br/>hr-mitra-prod, private")]

    openai["OpenAI<br/>gpt-5.4-mini"]
    resend["Resend<br/>send.hrmitra.online"]
    sentry["Sentry"]

    hr -->|HTTPS| web
    web -->|"/api"| api
    api --> sql
    api --> gcs
    api -->|queue + rate limits| redis
    api -->|verification email| resend
    resend -.->|email| hr
    redis --> worker
    scheduler -->|retries, 03:30 purge| redis
    worker --> sql
    worker --> gcs
    worker -->|"store=False"| openai
    api -.-> sentry
    worker -.-> sentry
    secrets -.->|keys at deploy| api
    secrets -.-> worker
```

## Dev

Dev is the Docker Compose stack on your machine (`make up`). Same code, but
storage is emulated and email is switched off. The LLM is real, the same
gpt-5.4-mini as prod.

```mermaid
flowchart LR
    you(["You, localhost:13000"])

    subgraph compose["docker compose"]
        web["web<br/>nginx"]
        api["api"]
        worker["worker"]
        scheduler["scheduler"]
        db[("postgres:16")]
        redis[("redis:7")]
        gcs[("fake-gcs-server")]
    end

    openai["OpenAI gpt-5.4-mini<br/>low-limit dev key"]
    log["API log<br/>confirmation and sign-in codes printed here"]

    you --> web --> api
    api --> db
    api --> gcs
    api --> redis
    api -->|EMAIL_PROVIDER=log| log
    redis --> worker
    scheduler --> redis
    worker --> db
    worker --> gcs
    worker -->|"store=False"| openai
```

| | Dev | Prod |
| --- | --- | --- |
| LLM | OpenAI gpt-5.4-mini, on its own key with a low spend cap | OpenAI gpt-5.4-mini — the app won't boot with the fake one |
| Email | Never sent. Each code is written to the API's log | Resend, from `noreply@send.hrmitra.online` |
| Files | `fake-gcs-server` container | Private GCS bucket, signed download URLs |
| Errors | Sentry optional | Sentry required |
| Signup attempts | 500 per hour | 5 per hour |
| Data | Seeded demo HRs and jobs, reset any time | Real people, no seed, no reset |

Prod refuses to start if it sees dev-style config: the fake LLM, log-only
email, no Sentry, API docs switched on, and so on (`prod_violations()` in
`backend/app/core/config.py`).

## Where the model is called and where code decides

One LLM call per job description, one per CV, and one per candidate the HR
asks questions for. Everything else is plain code. Editing an opening's form
never calls the model again; only a changed description is read again.

| Step | Who does it | Prompt (reasoning) | When |
| --- | --- | --- | --- |
| Read requirements **and** the job's form fields from a JD | **LLM** | `extract_requirements.v6` (none) | Once per JD, ~3 s |
| Write the form (experience, city, work mode, notice) into the requirements | Code (`requirements.apply_form`) | No prompt | After the read, and on every form edit |
| Pull text out of the CV file | Code (pdfminer, docx) | — | Every CV |
| Read who the candidate is **and** answer each requirement | **LLM** | `read_cv.v3` (low) | Once per CV, ~10 s |
| Pick an opening for a CV uploaded without one | Code, from the same answers | — | Only those CVs |
| Check requirements the easy way | Code (`rules.py`) | — | Every CV |
| Fill what the rules couldn't settle | Code, from the model's answers | — | Every CV |
| PASS / REVIEW / REJECT | Code (`policy.py`) | — | Every CV |
| Match % | Code (`policy.py`), after the decision | — | Every CV |
| Meets the job's bar? | Code (a list filter) | — | When the HR filters |
| Pre-screening questions for a candidate | **LLM** | `prescreen_questions.v3` (low) | When the HR presses the button, ~5 s |

The full logic, with an example of three CVs: [how screening decides](how-screening-decides.md).

**The model never makes the decision.** It reads, and it answers questions
about single requirements. The verdict is always code.

The rules only answer MET, NOT_MET or UNKNOWN. Only experience can be NOT_MET,
and only when the numbers make it plain (the job asks for four years and the CV
has two in total). Anything that's a matter of wording goes to the model. A
"matched" from the model with no quote from the CV is downgraded to
"uncertain".

### A CV, step by step

```mermaid
flowchart TD
    up["HR uploads CVs<br/>up to 100 per request"] --> save["File to GCS<br/>row = UPLOADED"]
    save --> q["Task on Redis stream"]
    q --> claim["Worker claims it<br/>row = PROCESSING"]
    claim --> text["Extract text<br/>code: PDF / DOCX"]
    text -->|"under 100 chars,<br/>encrypted, broken"| review1["REVIEW<br/>sent to a human"]
    text --> llm1{{"The one LLM call<br/>read_cv: facts + an answer<br/>per requirement of its opening<br/>(or of every OPEN job)"}}
    llm1 --> opening{"Has an opening?"}
    opening -->|no| pick["Score every OPEN job<br/>from the same answers,<br/>best one wins"]
    opening -->|yes| rules
    pick --> rules["Rules check<br/>MET / NOT_MET / UNKNOWN"]
    rules -->|"UNKNOWN: take the<br/>model's answer"| decide
    rules -->|settled| decide
    decide["policy.decide<br/>code only"]
    decide --> done["SCREENED<br/>PASS / REVIEW / REJECT"]

    claim -.->|"error: retry,<br/>4 attempts"| q
    claim -.->|out of attempts| failed["FAILED<br/>HR can retry"]

    classDef llm fill:#fde68a,stroke:#b45309,color:#000
    class llm1 llm
```

#### Example

The job is **Backend Developer, Pune**. The requirements read from its JD:

| Requirement | Kind | Required? |
| --- | --- | --- |
| 3+ years of backend development | Experience | Required |
| Python | Skill | Required |
| PostgreSQL | Skill | Required |
| Pune | Location | Required |
| Kubernetes | Skill | Preferred |

The HR uploads `asha_rao.pdf` on that job's page.

1. **Upload.** The file goes to GCS, and a row is created with status
   `UPLOADED`. The API puts a task on the queue and replies straight away.
2. **Worker picks it up.** The status becomes `PROCESSING`, and pdfminer pulls
   out about 4,000 characters of text, in a child process with a memory
   ceiling so a PDF built to expand to gigabytes is refused rather than taking
   the worker down. No model yet.
3. **LLM call 1** reads who she is, with a quote from the CV for each field:
   Asha Rao, Pune, 5 years in total, skills Python, Django, Postgres, Docker.
4. **Has an opening?** Yes, she was uploaded on the job's page, so no job
   picking is needed.
5. **Rules check.** Plain code, strict on purpose:

   | Requirement | Rule says | Why |
   | --- | --- | --- |
   | 3+ years backend | UNKNOWN | 5 ≥ 3, but the total doesn't say it was *backend* |
   | Python | MET | Named in her skills |
   | PostgreSQL | UNKNOWN | She wrote "Postgres"; the rules don't guess |
   | Pune | MET | Her CV says Pune |
   | Kubernetes | UNKNOWN | Not named |

6. **LLM call 2** is asked only about the three UNKNOWNs, and must quote the CV:
   - 3+ years backend → MATCHED, *"5 years building REST APIs in Python"*
   - PostgreSQL → MATCHED, *"Postgres"*
   - Kubernetes → UNCERTAIN, she mentions *"deployed on EKS"* but never says
     Kubernetes
7. **Decision (code).** No rule failed, and every *required* item is MATCHED.
   Kubernetes is only preferred, so it doesn't hold her back → **PASS**.
8. The row becomes `SCREENED` with the decision, the match %, the met /
   not-met lists and the quotes. The HR's screen updates on its next poll.

Two calls, about 6,000 tokens, roughly two-thirds of a US cent.

**How the same CV could have gone differently:**

- **She has 2 years in total.** The rule says NOT_MET for a required item, so
  the answer is **REJECT**: "2 years against a minimum of 3". This is the only
  way to get rejected.
- **The model can't find PostgreSQL anywhere.** That's MISSING, not a fail →
  **REVIEW**. A person decides; wording alone never rejects anyone.
- **The PDF is a scanned image with no text.** Step 2 finds almost nothing, so
  it goes straight to **REVIEW** without calling the model.
- **OpenAI times out.** The task is retried (4 attempts, spread over about
  three minutes). If they all fail, the row becomes **FAILED** and the HR can
  hit retry.

### A job

An opening starts from its JD alone (JD-first, 2026-10-05). The one read of
the JD also fills in the form, and the HR only checks it.

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant W as worker
    participant AI as OpenAI
    participant DB as PostgreSQL

    HR->>API: POST /jobs/drafts (JD file or typed lines)
    API->>DB: DRAFT "New opening", reviewed_at null
    API->>W: Queue extract_job_requirements
    HR->>API: /jobs/:id/setup polls the job
    W->>AI: extract_requirements.v6
    AI-->>W: Requirements, role profile, posting
    W->>DB: Fill the draft's empty fields from the posting
    W->>DB: Write the form into the requirements (code)
    API-->>HR: Form prefilled, fields from the JD named
    HR->>API: POST /jobs/{id}/review (the checked form)
    API->>DB: Claim an opening on the free plan, stamp reviewed_at
    API->>DB: Write the form into the requirements (code)
    HR->>API: Publish (PATCH status OPEN)
```

- **`POST /jobs/drafts`** takes a multipart `file` (PDF or .docx) **or** a
  `description`, exactly one (422 for neither or both). It is on the JD-upload
  meter (30 an hour per account) and claims nothing from the free plan, so a
  draft the HR walks away from uses up no opening.
- **One model call.** `extract_requirements.v6` returns the requirements, the
  role profile and a `posting`: title, department, work mode, city and the pay
  band with its period, never guessed. `requirements.form_from_jd` turns it
  into the form's own shapes, with experience and notice taken from the
  requirements and profile, and the worker fills only the draft's **empty**
  fields, so nothing the HR typed is overwritten. Any requirement the model
  gave years to is filed as EXPERIENCE.
- **`POST /jobs/{id}/review`** saves the whole form (the same fields as
  `POST /jobs`, less the description). This is when the opening is claimed
  against the free plan (403 `FREE_JOB_LIMIT_REACHED` past it), `reviewed_at`
  is stamped and `job.reviewed` audited; 409 `JOB_ALREADY_REVIEWED` the second
  time, after which the opening is edited with `PATCH`. Publishing an
  unreviewed draft is 409 `JOB_NOT_REVIEWED`.
- **The form wins, in code.** `requirements.apply_form` writes the form into
  the requirements and profile: the experience sets the EXPERIENCE minimum
  (a fresher has none) and the top of the range, the city the LOCATION entry
  (a remote role has none), the notice period the longest notice accepted.
  The worker applies it after the model answers too, so an edit made while the
  JD was being read still wins. Changing those fields later is free and
  instant: no second model call and no JD meter. Only a changed description is
  read again.
- **`POST /jobs`**, the whole form at once with an optional description, is
  unchanged. Duplicate uses it, and it claims the opening at creation.

In the browser, `/jobs/new` and the first-run screen ask only for the JD.
`/jobs/:id/setup` waits while it is read, then shows the form prefilled with a
note naming which fields came from the JD; saving reviews it and opens the
usual "Review and publish" dialog. An unreviewed draft's job page sends the HR
to its setup page.

### Signing up

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant M as Resend (prod) / log (dev)

    HR->>API: Register
    API->>M: Six-digit confirmation code
    M-->>HR: Email (prod only)
    HR->>API: Type the code
    API-->>HR: Address confirmed, signed in
```

Owners take a second emailed code on every sign-in (D22). Both flows, the life
of a code and why it holds at scale are in [authentication.md](authentication.md).

## Concurrency and timing

| Knob | Value | Where |
| --- | --- | --- |
| API processes per container | 1 (uvicorn) | `backend/app/__main__.py` |
| Worker processes per container | 1 | `compose.yaml`, `--workers=1` |
| Tasks at once per worker | **4** | `compose.yaml`, `--max-async-tasks=4` |
| Messages a worker reads at once | 1, so a message is read only when a slot is free | `backend/app/core/queue.py`, `READ_AT_ONCE` |
| Longest any task may run | 8 min, under the 10 min reclaim, so a running task is never handed to a second worker | same, `TASK_TIME_LIMIT_SECONDS` |
| DB pool per process | 5 + 5 overflow | `backend/app/core/db.py` |
| One LLM call timeout | 60 s | `backend/app/core/llm.py` |
| HTTP retries inside one call | 2 | same |
| Re-asks when the answer doesn't fit the schema | 2 | same |
| Task attempts | 3, starting 5 s apart, jittered, capped at 60 s | `backend/app/core/queue.py` |
| Dead worker's task picked up after | 10 min | same |
| Text extraction timeout | 30 s, 30 PDF pages max | `backend/app/core/documents.py` |
| Memory for one PDF parse | 512 MB, in a child process that is killed at the timeout | same, `MAX_PDF_PARSE_MEMORY_BYTES` |
| Largest request | 50 MB | `backend/app/core/request_limits.py` |

So one worker container screens **four CVs at a time**. A batch of 100 goes on
the queue at once and drains four by four. To go faster you add worker
containers, not processes. The limit you'll hit next is the database pool and
OpenAI's rate limit, which is why it's four and not taskiq's default of 100.

There's only ever **one scheduler**. Two would fire the nightly purge twice.

**Rate limits** (per account, per hour): 20 CV upload batches, 30 JD uploads,
10 screening retries, 30 sets of pre-screening questions. The free plan
(2026-09-27) gives each HR **500 CVs, 10 openings and 50 AI phone screens** (raised 2026-10-02 for the experimenting phase, back to 50 / 5 / 5 once established) in
prod; dev keeps 25 CVs so the limit is easy to test. Nothing is charged yet.

## What it costs

Measured on the 19-case evaluation set (`backend/evaluation/baseline.md`,
2026-09-24, gpt-5.4-mini, `read_cv.v1`):

- 19 model calls — one per CV — **49,023 tokens in, 8,094 out**
- That's about **2,600 in and 430 out per CV**

Before, on gpt-5-mini with two calls per CV, the same set took 32 calls and
54,611 output tokens: most of those were the model's hidden reasoning, which is
billed as output and was also most of the minute a CV took. At `low` effort
there is little of it left.

The price per CV isn't worked out here: check gpt-5.4-mini's per-token price on
OpenAI's pricing page, or set `OPENAI_INPUT_PRICE_PER_MTOK` and
`OPENAI_OUTPUT_PRICE_PER_MTOK` in `.env` and every call logs its own cost,
and Grafana's "Model spend" and "Cost per CV" cards add it up. A JD is one
short call (about 1.5k tokens in, 600 out); pre-screening questions are one
call per candidate the HR asks about.

A retry costs the same again, which is why retries are rate limited. Every call
logs its tokens and cost, and there's an alert when an hour burns 10× the same
hour yesterday (`ops/alerts.yaml`).

## Other outside services

| Service | Gets | Env |
| --- | --- | --- |
| OpenAI | JD text, CV text. No files, `store=False` | Both, separate keys |
| Resend | The HR's email and a six-digit code | Prod only |
| GCS | CV and JD files | Both (dev is the fake server) |
| Sentry | Crash reports, no personal data | Prod required, dev optional |

Details on what each keeps: [where data goes](data-processing.md).

## Housekeeping

The scheduler kicks off one periodic job at **03:30 UTC**: expired sessions
are deleted, and candidates older than **180 days** are wiped (file, name,
contact details, CV text, quotes). The application row stays, with no person
attached. At most 500 per night.

## Not built yet

- AI phone screens (the `calls` table and the telephony provider, T22 onwards)
- The prod VM itself (T27.3). A deployed dev (T27.2) was dropped
- Payment. The free CV allowance is the stand-in
