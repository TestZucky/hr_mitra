# Where this product's data goes

Four companies process data on HR Mitra's behalf. For each: **what is sent**,
**where it is processed**, **how long they keep it**, and **whether it is used
for training** (T30.3).

What is sent is read out of the code and is exact. What each provider keeps is
their published position, linked below, and is the part that can change without
anybody here noticing — so it carries the date it was last checked rather than
being written as though it were permanent.

**Last checked: 2026-09-26.**

| Provider | What it gets | Personal data |
| --- | --- | --- |
| [OpenAI](#openai) | CV text, job descriptions, **a candidate's interview audio** | **Yes — the whole CV, and the candidate's voice** |
| [Resend](#resend) | Codes to HRs; interview links to candidates; interview results to HRs | **A candidate's name, address and the role**, in their interview email |
| [Google Cloud Storage](#google-cloud-storage) | The CV and JD files, **interview recordings** | **Yes — the CV itself, and the recording** |
| [Sentry](#sentry) | Crash reports | Designed to carry none |

## OpenAI

**What is sent.** Three calls, and nothing else reaches them:

| Call | Payload |
| --- | --- |
| Requirements extraction | The job's title, description and form details (city, work mode, experience, notice): the HR's own words. One call per description, which also reads the form's fields out of it; editing the form sends nothing |
| Candidate extraction | **The full text of the CV** |
| Requirement matching | **The full text of the CV**, plus the requirements |
| The interview (D21), live | **The candidate's voice**, straight from their browser to OpenAI's GPT-Live model (`gpt-live-1`, since 2026-10-03), which also transcribes both sides for our server; the instructions carry their first name, the role, the company, the job description with its pay lines removed, and their questions. Sessions are opened with `store: false`. |
| The interview, afterwards | The questions and what they said on the call, to be marked; **their recorded voice** only for a call our server could not hear, sent once to be transcribed |

The interview is the one place audio reaches OpenAI, and the one place a
candidate's browser talks to OpenAI directly. Our server opens each session
with its own key and hands the browser only the connection answer, so the
browser never holds a key and cannot open a session of its own. Recordings are kept in
our bucket, never theirs, and deleted with the candidate (T30). **Camera
photos** taken during the call (2026-09-29, up to three per attempt, with the
candidate's consent) never reach OpenAI: they go from the browser to our API
and bucket only, and are deleted with the recording.

No CV file is uploaded. A CV reaches OpenAI as text in a request body, never as an
object they store on our behalf — which is why there is nothing at OpenAI for
an erasure request to delete, only something for them to stop keeping.

**Where.** OpenAI's own infrastructure; region is not pinned by this product.

**How long.** `store=False` on every call, set explicitly — the Responses API
defaults it to *true*, which would keep each request and answer retrievable
through their API for at least 30 days. With it off, what remains is
abuse-monitoring logging, **up to 30 days**, not retrievable by us or by them
as application state.

**Training.** No. OpenAI's stated position since 1 March 2023 is that API data
is not used to train or improve their models unless the customer opts in, and
this product does not.

**Not taken up:** zero data retention, which removes the abuse-monitoring copy
as well. It requires OpenAI's approval per account. Worth asking for before a
pilot puts real CVs through it.

## Resend

**What is sent.** Two messages: the code that confirms an address at signup,
and an owner's sign-in code (D22). Each carries the **HR's own address**, a
subject and six digits — no link. **No candidate data ever reaches Resend** —
nothing in this product emails a candidate, and Epic 4's interview is not in
this release.

**Where.** The United States, per their data processing addendum.

**How long.** Email and log data are retained **30 days** on the Free, Pro and
Scale plans while the account is active. On termination, customer data is
deleted **within 90 days**.

**Training.** No. Their addendum commits them to processing the data only to
provide the service, and not to retain, use or disclose it for anything else.

## Google Cloud Storage

**What is sent.** The uploaded **CV files** and **job description documents**,
as objects in a bucket this product owns. Dev and prod share no bucket (D9).

**Where.** The bucket's own location. **Not yet decided** — prod does not exist
and its bucket is created at deploy time, so choosing the region is T27.3's,
and it is the one decision on this page that is still open.

**How long.** *Ours, not theirs.* Objects live until this product deletes them:
the retention purge (T30.1) removes a CV once its period is up, and an erasure
request (T30.2) removes it immediately. Google's side of it is a deletion
deadline rather than a retention period — once we delete, they complete it
within a maximum of **180 days**, and after the contract ends there is a
recovery window of up to **30 days** before the same 180 applies.

**Training.** No. Their addendum instructs processing only to provide, secure
and monitor the services.

## Sentry

**What is sent.** Crash reports from the API, the worker and the browser
(T28.2) — and the configuration is built so that none of them carry a person:

- `send_default_pii` is off, so no IP address and no user identity;
- request bodies are **never** sent, and headers and cookies are scrubbed;
- a `before_send` hook scrubs again by field name, using the same list the logs
  use;
- the frontend sets no user context, and its breadcrumbs keep URLs that name
  ids, such as `/applications/{uuid}`, rather than names;
- a candidate's interview token is masked to `***` in every URL a report
  carries, from the API and from the browser, because the link is the
  candidate's only way into their interview. nginx masks it in its access log
  with the same pattern.

**The honest caveat**: an exception's own message is written by whatever raised
it, and this product takes care that its messages quote no CV. That is a
property maintained by review rather than enforced by a check.

**Where and how long.** Sentry's infrastructure, on whatever retention their
plan gives — **not yet configured**, because no DSN is set in any environment
(T28.2 ships the reporting; D7 ships somewhere to report from).

## What is not settled

Three things a pilot with real candidates needs, none of which code can supply:

1. **No data processing agreement has been signed with any of these four.**
   Each publishes one; none has been accepted on this product's behalf.
2. **The storage region is undecided** (above), which is also where a data
   residency commitment would have to be made.
3. **Sub-processor lists change.** Each provider reserves the right to add one
   with notice, and nothing here watches for that notice.

## Related

- [`environments.md`](environments.md) — what lives where, and the email
  sending setup
- [`../backend/README.md`](../backend/README.md) — configuration and the prod
  guards

### Sources

- OpenAI — [data controls in the API](https://developers.openai.com/api/docs/guides/your-data)
- Resend — [data processing agreement](https://resend.com/legal/dpa),
  [GDPR](https://resend.com/security/gdpr)
- Google Cloud — [Cloud Data Processing Addendum](https://cloud.google.com/terms/data-processing-addendum)
