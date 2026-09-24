# HR Mitra — Architecture in Detail

The [high-level design](architecture-hld.md) is the short version. This one
goes a level down: where the model is called and where plain code decides, how
much runs at once, what a CV costs, and how dev and prod differ.

## Prod

Prod runs on GCP. **None of it is provisioned yet** (T27.3), so this is the
target, not something running today.

```mermaid
flowchart LR
    hr(["HR in a browser"])

    subgraph gcp["GCP (prod)"]
        web["web<br/>nginx + React bundle"]
        api["api<br/>FastAPI, 1 process"]
        worker["worker<br/>taskiq, 4 tasks at once"]
        scheduler["scheduler<br/>exactly one"]
        sql[("Cloud SQL<br/>PostgreSQL 16")]
        redis[("Memorystore<br/>Redis")]
        gcs[("GCS bucket<br/>hr-mitra-prod, private")]
        secrets["Secret Manager"]
    end

    openai["OpenAI<br/>gpt-5-mini"]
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
gpt-5-mini as prod.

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

    openai["OpenAI gpt-5-mini<br/>low-limit dev key"]
    log["API log<br/>verification link printed here"]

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
| LLM | OpenAI gpt-5-mini, on its own key with a low spend cap | OpenAI gpt-5-mini — the app won't boot with the fake one |
| Email | Never sent. The link is written to the API's log | Resend, from `noreply@send.hrmitra.online` |
| Files | `fake-gcs-server` container | Private GCS bucket, signed download URLs |
| Errors | Sentry optional | Sentry required |
| Signup attempts | 500 per hour | 5 per hour |
| Data | Seeded demo HRs and jobs, reset any time | Real people, no seed, no reset |

Prod refuses to start if it sees dev-style config: the fake LLM, log-only
email, no Sentry, API docs switched on, and so on (`prod_violations()` in
`backend/app/core/config.py`).

## Where the model is called and where code decides

Four LLM calls exist in the whole product: two once per job, two per CV. Everything else is plain code.

| Step | Who does it | Prompt | When |
| --- | --- | --- | --- |
| Read requirements from a JD | **LLM** | `extract_requirements.v1` | Once per job |
| Write pre-screening questions | **LLM** | `prescreen_questions.v1` | Once per job, right after |
| Pull text out of the CV file | Code (pdfminer, docx) | — | Every CV |
| Read who the candidate is, plus projects and achievements | **LLM** | `extract_candidate.v3` | Every CV |
| Pick an opening for a CV uploaded without one | Code (rules only) | — | Only those CVs |
| Check requirements the easy way | Code (`rules.py`) | — | Every CV |
| Settle what the rules couldn't | **LLM** | `match_requirements.v3` | Only if something is left |
| PASS / REVIEW / REJECT | Code (`policy.py`) | — | Every CV |
| Match % | Code (`policy.py`), after the decision | — | Every CV |
| Meets the job's bar? | Code (a list filter) | — | When the HR filters |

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
    text --> llm1{{"LLM call 1<br/>extract_candidate"}}
    llm1 --> opening{"Has an opening?"}
    opening -->|no| pick["Score every OPEN job<br/>rules only, best one wins"]
    opening -->|yes| rules
    pick --> rules["Rules check<br/>MET / NOT_MET / UNKNOWN"]
    rules -->|anything UNKNOWN| llm2{{"LLM call 2<br/>match_requirements"}}
    rules -->|all settled| decide
    llm2 --> decide["policy.decide<br/>code only"]
    decide --> done["SCREENED<br/>PASS / REVIEW / REJECT"]

    claim -.->|"error: retry,<br/>3 attempts"| q
    claim -.->|out of attempts| failed["FAILED<br/>HR can retry"]

    classDef llm fill:#fde68a,stroke:#b45309,color:#000
    class llm1,llm2 llm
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
   out about 4,000 characters of text. No model yet.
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
- **OpenAI times out.** The task is retried (3 attempts in total). If they all
  fail, the row becomes **FAILED** and the HR can hit retry.

### A job

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant W as worker
    participant AI as OpenAI
    participant DB as PostgreSQL

    HR->>API: Create job (title + description)
    API->>W: Queue extract_job_requirements
    W->>AI: extract_requirements.v1
    AI-->>W: Structured requirements
    W->>DB: Save jobs.requirements
    HR->>API: Review or edit the requirements
```

### Signing up

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant M as Resend (prod) / log (dev)

    HR->>API: Register
    API->>M: Signed verification link
    M-->>HR: Email (prod only)
    HR->>API: Click link
    API-->>HR: Address verified
```

## Concurrency and timing

| Knob | Value | Where |
| --- | --- | --- |
| API processes per container | 1 (uvicorn) | `backend/app/__main__.py` |
| Worker processes per container | 1 | `compose.yaml`, `--workers=1` |
| Tasks at once per worker | **4** | `compose.yaml`, `--max-async-tasks=4` |
| DB pool per process | 5 + 5 overflow | `backend/app/core/db.py` |
| One LLM call timeout | 60 s | `backend/app/core/llm.py` |
| HTTP retries inside one call | 2 | same |
| Re-asks when the answer doesn't fit the schema | 2 | same |
| Task attempts | 3, starting 5 s apart, jittered, capped at 60 s | `backend/app/core/queue.py` |
| Dead worker's task picked up after | 10 min | same |
| Text extraction timeout | 30 s, 30 PDF pages max | `backend/app/core/documents.py` |
| Largest request | 50 MB | `backend/app/core/request_limits.py` |

So one worker container screens **four CVs at a time**. A batch of 100 goes on
the queue at once and drains four by four. To go faster you add worker
containers, not processes. The limit you'll hit next is the database pool and
OpenAI's rate limit, which is why it's four and not taskiq's default of 100.

There's only ever **one scheduler**. Two would fire the nightly purge twice.

**Rate limits** (per account, per hour): 20 CV upload batches, 30 JD uploads,
10 screening retries. Each HR also gets a free CV allowance: **500 in prod** (nothing is
charged yet), 25 in dev so the limit is easy to test.

## What it costs

Measured on the 19-case evaluation set (`backend/evaluation/baseline.md`,
2026-09-24, gpt-5-mini, `extract_candidate.v3`):

- 32 model calls, **61,598 tokens in, 52,662 out**
- That's about **3,200 in and 2,800 out per CV**, across 1–2 calls

v3 also reads projects and achievements, which added about 13% per CV (from
~$0.0052 on v2); most of it is the longer prompt sent with every CV.

Output is higher than input because gpt-5-mini is a reasoning model and bills
its thinking as output.

At gpt-5-mini's list price when this was written ($0.25 per million tokens in,
$2.00 out; check OpenAI's pricing page before quoting it):

| | Cost |
| --- | --- |
| One CV | ~$0.0064 (about two-thirds of a US cent) |
| 1,000 CVs | ~$6.40 |
| One HR using all 500 free CVs | ~$3.20 |
| One JD | Not measured. Two calls (requirements, then questions), likely about a cent together |

A retry costs the same again, which is why retries are rate limited. Every call
logs its tokens and cost, and there's an alert when an hour burns 10× the same
hour yesterday (`ops/alerts.yaml`).

## Other outside services

| Service | Gets | Env |
| --- | --- | --- |
| OpenAI | JD text, CV text. No files, `store=False` | Both, separate keys |
| Resend | The HR's email and a verification link | Prod only |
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
- The GCP environments themselves (T27.2 dev, T27.3 prod)
- Payment. The free CV allowance is the stand-in
