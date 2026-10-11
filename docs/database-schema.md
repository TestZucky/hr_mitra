# HR Mitra — V1 Database Schema

The complete V1 data model, drawn ahead of **T04 · Database foundation and first
migration**.

**The product model this schema serves** (decided 2026-09-21, replacing the
TDD's company / admin / recruiter model):

> An HR registers on their own. There is no company account, no admin inviting
> users, no roles and no quota. Pricing will be **per resume**; payment may be
> bypassed at first, with the first few CVs free. After registering, the HR
> uploads a JD and their details — at that point they are onboarded — then
> uploads CVs, and the rest is the TDD's flow.

Every table was reviewed against one question — **do we really need this in
V1?** — which took the model from 15 tables to **7**. What was removed, and
why, is recorded below so nobody re-adds it by reflex.

## The rules this schema was reviewed against

1. **A table exists only for a real entity with a real one-to-many.** If two
   tables are one-to-one in everything V1 actually does, they are one table. A
   table is not created for a relationship that only exists in a future feature.
2. **Every column is a fact about its table's subject**, and every column has a
   reader — a screen, an endpoint, a job or a constraint that uses it. No column
   "in case".
3. **Normalise first; collapse only what is provably one-to-one.** Repeating
   groups and lists-in-a-column are never the answer.
4. **Start with the tighter model.** Splitting a table out later is usually a
   plain `INSERT … SELECT` migration. Untangling a premature split means writing
   merge logic for data that has already diverged.
5. **A one-to-one side table needs a reason**: written far more often than its
   parent row, or needing its own access control. Large text is not a reason —
   PostgreSQL stores large values out of line (TOAST), and list queries simply
   do not select them.
6. **A table is named after what it actually holds.** Say the explicit thing.
7. **One word per concept, everywhere.** `phone_number` is always
   `phone_number`. A foreign key always ends in `_id` and says which table it
   points at.

## The HR's journey, mapped to tables

| Step | What is written |
| --- | --- |
| HR registers, verifies email | `hr_users` row; `email_verified_at` set |
| Payment — bypassed for now, first CVs free | Nothing. See "Not in the database yet" |
| HR uploads a JD and their details → **onboarded** | `jobs` row; `hr_users.company_name`. "Onboarded" is simply "has a job" — no flag |
| HR uploads CVs | One `applications` row per file |
| HR Mitra screens them | `applications` updated; one `cv_screenings` row per run |
| HR sends an AI interview link (D21) | One `interviews` row per invite |
| Anything security-relevant happens | `audit_logs` row |
| HR reports a wrong answer, rates us, or anybody writes in | `feedback` row, emailed to `FEEDBACK_INBOX` |

## Which story builds what

| Tables | Story |
| --- | --- |
| `hr_users`, `jobs`, `audit_logs` | T04.2 · First migration |
| `sessions` | T06 · Authentication |
| `applications`, `cv_screenings` | T10 · Schema: applications and screenings |
| `interviews` | T44 · Schema: interviews (replaces T22, dropped with phone calling — D21) |
| `task_runs` | T42.1 · Record every task (D20) — operational, not owned by an HR |
| `feedback` | Reports, milestone ratings and the contact form (2026-09-27), not owned by an HR |

## Entity relationship diagram

```mermaid
erDiagram
    HR_USERS ||--o{ SESSIONS : "signs in as"
    HR_USERS ||--o{ JOBS : "owns"
    HR_USERS ||--o{ APPLICATIONS : "owns"
    HR_USERS ||--o{ CV_SCREENINGS : "owns"
    HR_USERS ||--o{ INTERVIEWS : "owns"
    HR_USERS ||--o{ AUDIT_LOGS : "acts in"
    HR_USERS |o--o{ FEEDBACK : "tells us"
    FREE_PLAN_USAGE ||--o{ HR_USERS : "spent by, by email_key"

    JOBS ||--o{ APPLICATIONS : "receives"

    APPLICATIONS ||--o{ CV_SCREENINGS : "accumulates"
    APPLICATIONS ||--o{ INTERVIEWS : "invites to"

    HR_USERS {
        uuid id PK
        text name
        citext email UK "the login, unique"
        text company_name "the details given at onboarding"
        text password_hash "argon2id, null for an SSO-only HR"
        timestamptz email_verified_at "null until verified, open signup needs it"
        timestamptz locked_until "T06.3, null when not locked"
        varchar email_key "indexed, the hashed normal form of email, whose free plan"
        varchar country "ISO 3166 alpha-2, any country, picked at signup"
        timestamptz created_at
        timestamptz updated_at
    }

    FREE_PLAN_USAGE {
        varchar email_key PK "sha256 of the normalised address, never the address"
        int cvs_used "only goes up"
        int jobs_used "only goes up"
        int ai_calls_used "only goes up"
        timestamptz created_at
        timestamptz updated_at
    }

    SESSIONS {
        uuid id PK
        uuid hr_user_id FK "indexed"
        bytea token_hash UK "only the hash is stored"
        timestamptz created_at
        timestamptz expires_at "indexed for the purge job"
        timestamptz revoked_at "null while valid"
        boolean second_factor "opened through the emailed code, what /admin asks for"
    }

    JOBS {
        uuid id PK
        uuid hr_user_id FK "indexed, the owner"
        text title
        text description "the pasted JD"
        text department "T08.1a, nullable"
        text location "T08.1a, nullable"
        text work_mode "ONSITE, HYBRID or REMOTE; null only before 2026-09-29"
        varchar country "ISO 3166 alpha-2; null reads as IN"
        varchar currency "ISO 4217, follows country; null reads as INR"
        varchar unoffered_country "ISO 3166, a JD's country not offered yet, else null"
        boolean needs_work_rights "candidates must be allowed to work in country"
        boolean sponsors_visa "the employer sponsors a visa"
        int salary_min "whole units of currency per salary_period, CHECK: >= 0"
        int salary_max "whole units of currency per salary_period, CHECK: max >= min"
        text salary_period "CHECK: MONTH or YEAR; null only before 2026-10-05"
        numeric salary_min_lpa "LEGACY: written in step for INR, never read, dropped later"
        numeric salary_max_lpa "LEGACY: written in step for INR, never read, dropped later"
        smallint max_hike_percent "1 to 200; what the AI interviewer offers over current salary; null: no negotiation"
        text experience "T08.1a, free text; T13 extracts the comparable form"
        text notice_period "T08.1a, nullable"
        text jd_storage_uri "T09.2b, private GCS object name, never public"
        text jd_file_name "T09.2b, as uploaded, shown to HR"
        jsonb requirements "extracted by T13, editable by HR"
        text requirements_status "CHECK: PENDING, READY, FAILED"
        text status "CHECK: DRAFT, OPEN, HOLD, CLOSED (T36: HOLD is paused)"
        timestamptz archived_at "null while in the HR's list; the soft delete"
        timestamptz reviewed_at "default now(); null on a JD-first draft until its form is saved"
        timestamptz created_at
        timestamptz updated_at
    }

    APPLICATIONS {
        uuid id PK
        uuid hr_user_id FK "indexed, the owner"
        uuid job_id FK "indexed, null when uploaded from the jobs list and matched to none"
        text status "CHECK: UPLOADED, PROCESSING, SCREENED, FAILED, TELEPHONIC_ROUND, SHORTLISTED, REJECTED, NOT_A_CV"
        text failure_reason "what HR is shown when status is FAILED or NOT_A_CV"
        text attention_done "CHECK: the overview pile the HR marked done with this candidate in it"
        text candidate_name "personal data, extracted from the CV"
        citext candidate_email "personal data; the index with hr_user_id waits for T30"
        text candidate_phone_number "personal data, shown to the HR; nothing dials it since D21"
        text cv_file_name "as uploaded, shown to HR"
        text cv_storage_uri "private GCS object, never public"
        text cv_content_hash "unique with job_id, duplicate detection"
        text cv_parsed_text "personal data, never selected by list queries"
        jsonb cv_parsed_data "personal data, extracted fields"
        jsonb prescreen_questions "first-call questions, written when the HR asks"
        timestamptz created_at
        timestamptz updated_at
    }

    CV_SCREENINGS {
        uuid id PK
        uuid hr_user_id FK "the owner"
        uuid application_id FK "indexed with created_at, append-only"
        text decision "CHECK: PASS, REJECT, REVIEW"
        jsonb matched_requirements "each item carries its CV evidence"
        jsonb missing_requirements
        jsonb uncertain_requirements
        text reason "the plain-language explanation HR reads"
        text model_name "null when the rules alone decided it (T17.1)"
        text prompt_version "null with model_name"
        timestamptz created_at "latest row wins"
    }

    INTERVIEWS {
        uuid id PK
        uuid hr_user_id FK "indexed, the owner and the inviter"
        uuid application_id FK "indexed"
        bytea token_hash UK "the emailed link, only the hash is stored"
        text status "CHECK: INVITED, OPENED, IN_PROGRESS, COMPLETED, EXPIRED, CANCELLED, FAILED"
        timestamptz expires_at
        text provider "unique with provider_session_id, D6 after the T43 spike"
        text provider_session_id "a repeated webhook cannot create a second interview"
        timestamptz consented_at "nothing starts without it"
        timestamptz started_at
        timestamptz ended_at
        text end_reason
        jsonb transcript "most sensitive, speaker turns, never selected by list queries"
        jsonb answers "notice period, salary, location, interest, the candidate's questions"
        text summary "sensitive"
        text recommendation "CHECK: PROCEED, UNSURE, DO_NOT_PROCEED; the HR decides"
        jsonb recommendation_reasons "each quotes the transcript"
        timestamptz created_at
        timestamptz updated_at
    }

    AUDIT_LOGS {
        bigint id PK "identity, high volume and never referenced"
        uuid hr_user_id FK "null for a failed login by an unknown email"
        text action "e.g. LOGIN_SUCCEEDED, SCREENING_RETRIED"
        text entity_type
        uuid entity_id
        jsonb metadata "never personal data"
        inet ip_address
        timestamptz created_at "indexed with hr_user_id"
    }
```

## Why each table exists

| Table | The one-to-many that justifies it |
| --- | --- |
| `hr_users` | The customer and the tenant. Everything hangs off it. |
| `sessions` | One HR, many logins (laptop and phone), each revocable on the server (D4). |
| `jobs` | Many openings per HR. |
| `applications` | Many CVs per job. One row is one CV submitted to one job. |
| `cv_screenings` | Many per application: a retry inserts a new row and history is kept. |
| `interviews` | Many per application: an expired or cancelled link, then a new invite. |
| `audit_logs` | Many per everything. Append-only. |
| `feedback` | Many reports and ratings per HR, and contact messages from nobody in particular. |
| `free_plan_usage` | One plan per person, spent by any account whose address is theirs (`name+x@`, Gmail's dots, or the same address signed up again). Not owned by an account, so deleting one leaves it; holds a hash, not the address (2026-09-28). |
| `payments` | Many purchases per HR, each with its checkout at the payment provider (Dodo Payments, `docs/payments-dodo.md`). Kept when the account is deleted (`hr_user_id` set to null): a financial record (2026-10-02). Its provider columns are renamed for Dodo when billing is built (T33.1). |
| `plan_grants` | One per purchase (or given by the owner): the CVs and AI phone screens it gives, with its own counters, so a returned credit goes back to the grant that paid. Keyed by `email_key` like `free_plan_usage`, never expires. `applications.cv_grant_id` and `interviews.call_grant_id` say which grant paid, null when Free did (2026-10-02, `docs/plans-and-credits.md`). |

### The job detail columns (T08.1a)

Added after the first migration, and **all nullable**. The openings that
existed before them genuinely have no department or pay band, and a default
would stamp every historic row with a value that may not be true for it — the
API requires all six on the way in, so new rows are complete. A JD-first
draft is the one exception: it holds only what its JD stated until the HR
saves the whole form (`jobs.reviewed_at` below). Tightening to `NOT NULL` is a
later change, once every row has been filled in.

### The pay band: rupees and a period (2026-10-05)

An opening's pay is stored as the HR typed it: `salary_min` and `salary_max`
are whole units of the opening's currency (`integer`, never a float; rupees
for every opening before 2026-10-07), per `salary_period`, `MONTH` or `YEAR`. A cook is hired at "₹25,000 a month" and a developer at "18 LPA", and
each is shown back the way it was written. Nothing else is supported: no daily
or hourly pay. Anything that compares pay works in a year
(`app/core/pay.py`), so the two periods never meet. The API caps the band at
₹9.99 crore a year in either period (999.99 LPA, also the most the legacy
columns hold).

`ck_jobs_salary_period_set` allows only the two periods,
`ck_jobs_salary_band_range` keeps a band from running backwards and
`ck_jobs_salary_min_not_negative` keeps it at or above nought, for every
writer, not only the API; `NULL` on either side makes a check unknown rather
than false, which is what allows a band open at one end.

**`salary_min_lpa` and `salary_max_lpa` are legacy.** Before the period, the
band was lakhs per annum in `numeric` columns. Migration `f3a8c1d5e962` added
the three columns above and copied every band over as rupees a `YEAR` (18 LPA
is 1800000). The LPA pair is still written in step on every change, so a
rollback to the previous release reads the right band, but nothing reads it
any more. A later release drops it, after repeating the backfill for any row
the old release wrote in between (it touches only rows still without a
period). `ck_jobs_salary_range` stays with them until then.

### `jobs.country` and `jobs.currency`: openings outside India (2026-10-07)

An opening is in one country from a fixed list (`app/core/countries.py`:
India, the Gulf, Singapore, Malaysia, the US, the UK, Canada, Australia, New
Zealand, Germany, the Netherlands, Ireland, France and Japan), and its pay band
is in that country's currency. **The currency follows the country** and is
never written on its own: the API takes the country and the repository sets
the currency (`keep_pay_in_step`). It is stored rather than worked out each
time because payments, later, charge in a currency too. The place within the
country stays free text in `location` ("Dubai, United Arab Emirates").

Migration `a6d1c8e4f273` set every existing opening to IN and INR. Both are
nullable: a JD-first draft whose JD named no country has none until its form
is saved, and an opening the previous release makes during a deploy has none
either; both read as India and rupees. The country is fixed once the opening
is published, like its location. Lakhs are the rupee's alone, so the legacy
LPA pair is null for a band in any other currency, and the band's cap
(99,999,000 a year) is in the opening's own currency.

### `jobs.unoffered_country`: a JD for a country not offered (2026-10-11)

When a JD names a country no opening can be in yet (in `app/core/world.py`
but not `app/core/countries.py`), the draft keeps it here and gets no
country, city or pay from it. The form tells the HR we will reach out once
it is offered, and the owner dashboard counts it beside the HRs who signed up
from there ("Countries waiting"). The opening's own `country` stays an
offered one.

### `jobs.needs_work_rights`, `jobs.sponsors_visa` (2026-10-11)

Two switches on the opening's form, both off by default. The first says a
candidate must be allowed to work in the opening's country: a work right,
never a nationality. The second, shown only with the first, says the
employer sponsors a visa. A CV whose country (`cv_parsed_data.country`, an
ISO code read off the CV) is not the opening's gets a flag on its screening
naming both; it never changes the verdict. Both stay editable once published,
since a flag judges nobody.

### `hr_users.country`: where the HR is (2026-10-11)

Picked at signup from every country (`app/core/world.py`), not only the ones
an opening can be in, so we see where interest comes from. **Only an HR in a
country an opening can be in (`app/core/countries.py`) can use the app**: the
others sign in to a page saying we will reach out by email once their country
is offered, and making an opening refuses them (403 `COUNTRY_NOT_OFFERED`).
Accounts made before signup asked are India, the column's default. It sets
nothing about an opening, whose own country is `jobs.country`; payments will
read it.

### `jobs.reviewed_at`: a JD-first draft's checked form (2026-10-05)

When the HR saved the opening's form. A draft opened from a JD alone
(`POST /jobs/drafts`) has none: the one read of the JD fills in its form, and
it stays null until the HR checks and saves it (`POST /jobs/{id}/review`).
Until then the draft counts against no plan and cannot be published
(409 `JOB_NOT_REVIEWED`). The column defaults to `now()`, so every opening
made before it, every opening made through the whole form (`POST /jobs`,
Duplicate) and every insert by the previous release during a deploy is
reviewed already. Migration `b7e2d94c1a05`; `now()` is stable, so Postgres
adds it without rewriting the table.

### `jobs.archived_at` — the soft delete

There is no hard delete for an opening, and there is not meant to be.
`applications.job_id` is `ON DELETE RESTRICT` precisely so that removing a job
cannot destroy every CV sent to it from one statement, so "delete this job" is
recorded as a timestamp instead: the row, its candidates, their screenings and
the files all stay, the opening leaves `GET /jobs`, and
`POST /jobs/{id}/restore` puts it back.

A timestamp rather than a boolean — both say whether, only one says when, for
the same eight bytes. Not indexed: the list narrows by `hr_user_id` first, which
`Owned` already indexes, and one HR's openings are tens of rows.

Separate from `status`, which it is deliberately **not** a fourth value of:
closing is something that happened to the hiring and archiving is a decision
about the HR's own screen, and either can be true without the other.

## What was removed, and why

**`companies` → gone; the HR is the tenant.** An HR registers independently, so
a company row would be one-to-one with its only user. The company survives as
what it now is — a detail the HR types in: `hr_users.company_name`.

**Roles and `job_assignments` → gone.** ADMIN, HR and RECRUITER existed to
divide work inside a company account. With one person per account there is
nothing to divide: whoever owns the row may do everything to it. Permission
checks shrink to one question — *is this row yours?*

**`company_phone_numbers` → three columns on `hr_users`.** An independent HR
calls from their own number: one HR, one number. `calls.from_phone_number`
snapshots the number actually used, so history stays true if the HR changes it.
These columns are provisional until the T21 telephony spike names a provider.
**Update 2026-09-25 (D21): gone too.** Phone calling is dropped for an
interview link sent by email, so the HR has no number to store and `calls` is
replaced by `interviews`.

**Quota: `company_limits`, the limit columns, `usage_events` → gone.** There is
no quota. Pricing is per resume and not built yet.

**`candidates` + `resumes` → into `applications`.** Nothing in V1 uses a
candidate across jobs: there is no `/candidates` endpoint, and the API takes
CVs at `POST /jobs/{job_id}/applications` (T14.1) — a batch of files, each of
which becomes one row. One uploaded file is one candidate is one application. Keeping them apart would have forced identity-matching and
merge logic with no feature behind it (the upload creates a *placeholder*
candidate before the email is even known). Collapsed, an upload is one `INSERT`,
and the contact details are honestly what they are — what *this CV* said. The
duplicate index `(job_id, cv_content_hash)` also becomes natural. If a
candidate-pipeline feature arrives, `candidates` is split out with one
`INSERT … SELECT DISTINCT`.

**`user_credentials` → into `hr_users`.** An HR has at most one password.
`password_hash` is nullable from day one, so Google SSO later adds one nullable
column — an instant metadata change in PostgreSQL, not a data migration.

**Columns with no reader, removed:** `role`, `is_active` (no admin exists to
deactivate anyone; an abusive account is handled with `locked_until`),
`created_by_user_id` / `requested_by_user_id` (the owner *is* the creator),
`sessions.last_seen_at`, `sessions.ip_address` / `user_agent` (the login is in
`audit_logs`), `resumes.size_bytes` / `content_type` (GCS holds both),
`resumes.parse_status` (replaced by `failure_reason`, which HR can read), and
`failed_attempts` (the counter lives in Redis).

### The one trade-off being accepted

Keying everything on `hr_user_id` is right for independent HRs. If **teams**
arrive later — two HRs at one company sharing jobs — tenancy must be re-keyed:
add an `accounts` table, add `account_id` beside every `hr_user_id`, backfill
one account per HR. That is the one migration here that is *not* a simple
`INSERT … SELECT`. It is mechanical, because every owned table carries the same
column with the same name, but it touches every table and every query. Accepted
knowingly: building the company layer now would mean carrying a one-to-one table
and a roles system for a feature nobody has asked for.

## Naming

**`users` → `hr_users`.** The earlier objection was that the table held three
roles, so naming it after one of them would be wrong. With roles gone, the table
holds HRs and nothing else, so it says so. The `_users` suffix keeps the meaning
"an account that logs in" — a candidate never logs in and is never a user — and
gives foreign keys a clear name: `hr_user_id`.

**`screenings` → `cv_screenings`.** The product has two screenings — the CV
screening and the AI screening *call*. A bare `screenings` does not say which.

**`jobs` stays, with one rule for the code:** a row in `jobs` is a job; work on
the Redis queue is always a **task**. Queue libraries ship their own `Job`
class, so without this rule the word means two things in one file.

**Columns.** A phone number is `phone_number` in every table
(`candidate_phone_number`, `from_phone_number`, `to_phone_number`). Prefixes mark
whose fact it is inside `applications`: `candidate_*` came from the person,
`cv_*` describes the file. Timestamps are `*_at`, tables are plural
`snake_case`.

## Conventions

**Tenancy.** `hr_user_id` is on every owned table, including ones that could
reach it through a join. This is deliberate redundancy, not a missed collapse:
it is what every query filters on and what the isolation test asserts, so one HR
can never read another HR's candidates even if a join is forgotten.

**Types.** `timestamptz` everywhere. UUID primary keys, v7 so inserts stay
ordered in the index; `audit_logs` alone uses a `bigint` identity. Every foreign
key is indexed — PostgreSQL does not do that for you. Enumerations are `CHECK`
constraints, not native `ENUM` types, which are painful to change.

**History, not overwrites.** `cv_screenings` is append-only. `calls` is updated
in place by webhooks, keyed by `(provider, provider_call_id)`.

**Files live in GCS.** `jobs.jd_storage_uri`, `cv_storage_uri` and
`recording_uri` point at private objects behind an access-controlled download
endpoint. Each holds the object's **name within the environment's bucket**, not a
`gs://` URI: the bucket is configuration, so moving it is not a data migration.

## Personal and sensitive data

The columns retention and deletion (T30) must reach. A candidate is deleted by
`hr_user_id` plus `candidate_email` or `candidate_phone_number` on
`applications`; `cv_screenings` and `calls` follow by cascade. **The GCS
objects do not** — no `DELETE` reaches them, so T30.2 removes them itself or a
CV outlives the row that named it.

`applications.job_id` is `ON DELETE RESTRICT`, not cascade: deleting an opening
would otherwise destroy every CV sent to it from one statement.

`applications.job_id` is **nullable** (T35.1). A CV uploaded from the jobs list
at `POST /applications` has no opening until the worker matches it to the
one it fits best, and keeps none if it fits nothing — it is still the HR's CV,
listed at `GET /applications?opening=none`. The duplicate index treats nulls as
distinct, so it guards CVs with an opening only; the upload checks the ones
without. `hr_user_id`
cascades on every owned table, so closing an account still removes everything.

| Table | Columns | Sensitivity |
| --- | --- | --- |
| `hr_users` | `name`, `email`, `phone_number` | Personal — the customer |
| `applications` | `candidate_name`, `candidate_email`, `candidate_phone_number` | Personal |
| `applications` | `cv_storage_uri` (the file), `cv_parsed_text`, `cv_parsed_data`, `prescreen_questions` | Personal — the CV itself, and questions written from it |
| `cv_screenings` | `matched_requirements` (quotes CV evidence), `reason` | Personal |
| `calls` | `to_phone_number`, `transcript`, `summary`, `answers` | Sensitive |
| `calls` | `recording_uri` (the audio) | Most sensitive |
| `feedback` | `message`, `contact_name`, `contact_email` | Personal: somebody's own words, which can quote a CV |

`audit_logs.metadata` holds no personal data, so the trail survives a deletion.

## Unique constraints

| Constraint | Why |
| --- | --- |
| `hr_users.email` | One account per email address |
| `sessions.token_hash` | A token resolves to exactly one session |
| `applications (job_id, cv_content_hash)` | The same file uploaded twice to one job is reported, not screened again |
| `calls (provider, provider_call_id)` | A repeated webhook cannot create a second call |

## Not in the database yet

- **Spending from a grant.** `payments` and `plan_grants` exist (2026-10-02),
  but nothing writes them until billing is built after launch; every CV and
  call is still paid by `free_plan_usage`.
- **Email-verification and password-reset tokens** are signed and stateless; no
  table.
- **Rate-limit and failed-login counters** live in Redis (T06.3), and so
  does the lock they lead to, per account and address, so a stranger's
  guesses never lock the HR out. `hr_users.locked_until` is no longer written
  or read, and is left for a later release to drop.
- **The background task queue** is Redis-backed (D2, T11).
- **Prompts and the evaluation set** (T18) are versioned in the repo; only
  `model_name` and `prompt_version` are stored per screening.

## What this changes in the plan

To be reflected in `implementation-plan-v1.md` once this schema is agreed:

- **T04.2** — first migration is `hr_users`, `jobs`, `audit_logs`; no
  `companies`, no `role`. "`company_id` on every tenant-owned table" becomes
  `hr_user_id`.
- **T05 / isolation tests** — "Company A cannot see Company B" becomes "HR A
  cannot see HR B".
- **D4** — credentials are nullable columns on `hr_users`. **D8** — closed.
- **T06** — gains self-registration and email verification; creates `sessions`.
- **T07 and T32** — the role matrix, user management and job assignment are
  dropped; what remains is one ownership check.
- **T10** — becomes `applications` and `cv_screenings`.
- **T22 / T23** — no phone-numbers table; the HR verifies their own number.
- **T31** — usage limits dropped. **T33** — billing becomes pay-per-resume.

## Sources for the rules

- [Database design basics — Microsoft](https://support.microsoft.com/en-us/office/database-design-basics-eb2159cf-1e30-401a-8084-bd4f9c9ca1f5) — a table's columns store facts only about that table's subject.
- [Database Modelization Anti-Patterns — The Art of PostgreSQL](https://tapoueh.org/blog/2018/03/database-modelization-anti-patterns/) — normalise first and fix only the problems you actually have; multiple values in one column is an anti-pattern.
- [Why you should avoid tables with many columns — Azimutt](https://azimutt.app/blog/why-you-should-avoid-tables-with-many-columns-and-how-to-fix-them) — split one-to-one only for a coherent group tied to a distinct feature.
- [Database naming standards — Devart](https://blog.devart.com/sql-database-naming-standards.html) — pick one convention and apply it without exception.
