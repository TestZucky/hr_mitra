# Production readiness

Status: **not ready for production** (review of 2026-09-28, after PR #336;
refined 2026-09-30 for a solo, low-scale start).
No cross-tenant access was found and the backend suite passed; what stands in
the way is below.

This is the one list of everything that has to happen before real HRs use
HR Mitra. When an item is done, tick it and name the PR. When a new one is
found, add it here in the stage it belongs to.

## How this list is sized

One person builds and runs HR Mitra, and the first users are a handful of
HRs. So the rule for every item is: **the cheapest thing that is safe**, and
nothing that needs a second person, a second server or a monthly bill that
does not scale with use. Anything built for scale waits until there is scale,
under "Later" with the sign that says it is time.

The work comes in three stages:

1. **Before the test with 1 or 2 accounts**: prod boots, is reachable over
   HTTPS, keeps its data, and cannot run up a bill.
2. **Before posting it publicly**: strangers cannot burn the email or AI
   allowance.
3. **Later**: only when usage asks for it.

Hosting is the one-VM plan in [cost-reduction-plan.md](cost-reduction-plan.md),
sized down for the start (below).

## The monthly bill at the start

About **₹2,300 to ₹2,400 a month** fixed, most of it the VM, plus OpenAI by
usage. Estimates from the 2026-09-27 price check at about ₹88 to the dollar;
confirm on the pricing pages when creating the VM.

### Fixed

| Service | What it does | ₹ / month |
| --- | --- | --- |
| GCP e2-small VM, Mumbai (2 shared vCPU, 2 GB) plus a 2 GB swap file | Runs everything in Docker Compose: API, worker, scheduler, Postgres, Redis, web | ~₹1,300 |
| 20 GB balanced disk | VM storage | ~₹175 |
| Static external IPv4 | Public address for the domain; charged whether static or not | ~₹320 |
| GCS bucket | Uploaded CVs, recordings, nightly `pg_dump` backups | ~₹90 |
| Domain (.com or .in) | ~₹800 to ₹1,200 a year | ~₹70 to ₹100 |
| Sentry (Developer plan) | Error tracking and email alerts | ₹0 |
| Resend (free plan) | Codes, interview links, welcome emails; 3,000 a month, 100 a day | ₹0 |
| Uptime check (GCP) | Emails when the site is down | ₹0 |
| Cloudflare Turnstile | Bot check on signup | ₹0 |
| **Subtotal** | | **~₹1,950 to ₹2,000** |
| 18% GST on GCP | | ~₹340 |
| **Fixed total** | | **~₹2,300 to ₹2,400** |

A new Google Cloud account comes with trial credit (check the current offer
when signing up), which can cover the first months.

### By usage

| Service | Unit cost | Guard |
| --- | --- | --- |
| OpenAI: CV screening (gpt-5.4-mini) | ~₹0.35 per CV | Hard monthly limit on the prod project, for example $20 (~₹1,750), see "Spend caps" |
| OpenAI: voice interview (realtime-mini, 10 min) | ~₹12 per call | Same limit |
| Razorpay (once billing is live; on hold) | ~2% + GST per payment, no monthly fee | None needed |

Example: 5 HRs each screening 100 CVs and running 10 voice interviews is about
₹175 of screening plus ₹600 of calls, roughly ₹775 of OpenAI. A realistic
first month is **₹2,500 to ₹4,500** in total.

### Later, with what it would cost

| Item | Extra ₹ / month | When |
| --- | --- | --- |
| e2-medium VM (one stop and start) | ~₹1,250 | Memory runs short |
| Resend Pro | ~₹1,750 | More than 100 emails a day |

Left out on purpose: Cloud SQL and Memorystore (~₹26,000 a month with HA), a
GCP dev environment (~₹15,000), Prometheus and Grafana on the VM (memory the
small VM does not have), daily disk snapshots (the nightly database dump
covers it), self-hosted Sentry (16 GB of RAM).

## Spend caps (stage 1, all settings, no code)

The one way a small project gets a heavy bill is something running away
unnoticed. Each of these is a few minutes in a dashboard:

- [ ] **OpenAI**: a monthly budget on the prod project with a hard limit (for
  example $20 to start) and an email at 50%. When it is hit, AI calls fail
  instead of billing.
- [ ] **Google Cloud**: a budget of about $30 with email alerts at 50%, 90%
  and 100%.
- [ ] **Resend**: stay on the free plan (3,000 emails a month, 100 a day). Its
  daily limit is itself a ceiling on email spend.
- [ ] **Sentry**: the free plan stops taking errors at its quota; it never
  bills.

## Stage 1: before the test with 1 or 2 accounts

### Code, fixed

- [x] PDF decompression bomb: PDFs are parsed in a child process with a memory
  cap, as DOCX already was. PR #337.
- [x] Worker prefetch: the broker read 100 tasks at a time against 4 running,
  and a task in PROCESSING could be claimed twice. Now one at a time, an
  8-minute task limit, and the claim takes a row lock. PR #337.
- [x] A CV the model failed to read became a 50% match and was REJECTED at a
  60 bar. A failed read no longer gets a match %. PR #337.
- [x] An interview call that timed out counted every planned question as
  missed and FAILED. Scoring now counts only the questions reached. PR #337.
- [x] The interview token was sent to Sentry in the request URL, from backend
  and frontend. Masked in both. PR #337.

### Code, open

- [ ] **Prod cannot boot.** `STORAGE_SIGNER` only accepts `dev-key`, and the
  prod checks refuse `dev-key` (`backend/app/core/config.py:303`, `:478`).
  Add an `iam` signer that signs download links through the VM's service
  account. No key file to store or rotate.

### Deploy, open

One PR: a `compose.prod.yaml` and a runbook in `docs/environments.md`.

- [ ] **`compose.prod.yaml`**: api, worker, scheduler, web, db, redis and
  Caddy. No gcs emulator, no seed, no Prometheus, no Grafana. Restart
  policies and a memory limit per container sized for 2 GB.
- [ ] **HTTPS with Caddy**: it gets and renews the Let's Encrypt certificate
  by itself, with a three-line config. Any DNS provider works.
- [ ] **`TRUSTED_PROXY_CIDRS`** set to the compose network, so rate limits see
  the visitor's address and not Caddy's. Without it every per-IP limit is one
  limit for the whole site: 5 signups an hour for everyone
  (`backend/app/core/http.py:26`).
- [ ] **Migrations in the deploy steps**: `alembic upgrade head` in a one-off
  container before the new ones start. A documented command, not a pipeline.
- [ ] **Backups**: a nightly cron on the VM runs `pg_dump` into a GCS bucket
  that deletes dumps after 14 days. **One restore actually tried** before the
  test accounts go in.
- [ ] **Sentry**: two free projects, DSNs and the commit hash set. Prod refuses
  to boot without `SENTRY_DSN` and with `GIT_SHA` at `unknown`
  (`backend/app/core/config.py:400`). See "Sentry" below.
- [ ] **Knowing it is down**: a free Google Cloud uptime check on the site
  that emails you, and Sentry's email on a new issue. That is the whole alert
  setup for now; `ops/alerts.yaml` waits for Prometheus (under "Later").

### Accounts, open (yours, no code)

- [ ] Google Cloud project with billing, the budget above, the VM, a static
  IP and one private bucket.
- [ ] A domain, with an A record to the VM's IP.
- [ ] A prod OpenAI key on its own project, with the hard limit above and a
  usage tier that allows realtime.
- [ ] Resend: the sending domain is already verified (T34).

## Stage 2: before posting it publicly

Once the link is public, a script can start thousands of signups. Each one
sends a code, which on Resend's free plan uses up the 100 a day and blocks
every other email (interview links included), and bounces can get the account
suspended. Nothing here costs money; about a day of work for the first two.

- [ ] **Cloudflare Turnstile** (free CAPTCHA) on signup, "Send a new code" and
  forgot password. None of the three has one today. Works without moving DNS
  to Cloudflare.
- [ ] **A global daily cap on auth emails**, below Resend's 100 a day so
  interview links still go out: about 50 to start. After it, new signups are
  told to come back later.
- [ ] **Say whether an account exists**, on signup, login and forgot password.
  See the decision below; ship it with Turnstile, not before.

How the two protections work is under "Turnstile" and "The daily cap" below.

## Later, when usage asks for it

| Item | Do it when |
| --- | --- |
| Prometheus, Grafana and the rules in `ops/alerts.yaml` on the VM (Grafana with anonymous access off, `compose.yaml:479`, and not on the public internet) | Something goes wrong that Sentry and the uptime check did not show, or on the move to e2-medium |
| An alert on auth email volume (more than about 100 in an hour) | Needs Prometheus; until then the daily cap is the guard |
| e2-medium VM | Memory stays near full, or the worker is killed for memory |
| Daily disk snapshots | Restoring the VM itself, not only the database, would take too long by hand |
| Refuse disposable email domains (mailinator and similar) | Fake signups get past Turnstile |
| Postgres to Cloud SQL | Revenue pays for it; the first thing to move off the VM |
| Paid plans and billing (T33, Razorpay) | After the pilot, per [`docs/payments-razorpay.md`](../../docs/payments-razorpay.md) |

## Known issues, not blocking

- [ ] The scheduler kicks each cron job about 12 times in the minute it is due.
  Older than the review.

## Sentry

Sentry is the error tracker: an unhandled error in the API, the worker or a
browser is reported with its stack trace, the request, the release and how
many people it hit, grouped into one issue however often it repeats. Both
sides are built in (T28.2): `sentry-sdk[fastapi]` in the backend and
`@sentry/react` in the frontend. Unset, nothing is sent, which is why local
reports nothing.

**No container.** The Sentry SDK inside the app pushes each error over HTTPS
to sentry.io, so it costs the VM nothing. For one person it is also the
cheapest monitoring there is: it says which error and where, and emails you.

Setting it up:

1. Sign up at sentry.io. The free Developer plan (one person, a few thousand
   errors a month) is enough; check their pricing page for the current limits.
2. Make two projects, **Python (FastAPI)** and **React**, and copy each DSN.
3. `SENTRY_DSN` in the prod env of the API, worker and scheduler.
4. `VITE_SENTRY_DSN` as a **build argument** of the web image: Vite bakes it in
   at build time, so setting it on a running container does nothing.
5. Build with the commit hash, so errors group by the release that caused
   them: `GIT_SHA` for the backend image (prod refuses to boot while it is
   `unknown`) and `VITE_GIT_SHA` for the web image.
6. Set an alert rule in Sentry (email on a new issue) and throw one test error
   after the first deploy to see it arrive.

## Turnstile: every signup proves it came from a real browser

1. The signup page loads a Cloudflare script that checks the browser (that
   JavaScript runs, timing, fingerprints). For a person it is invisible, or at
   most one "I'm human" checkbox.
2. A browser that passes gets a **token**: single use, valid for about 5
   minutes, bound to our site.
3. The form sends the token with the email.
4. Before anything else, the backend asks Cloudflare (siteverify, with our
   secret key) whether the token is real and unused. If not, `400`, and no code
   is made and no email sent.

A script posting straight to `/api/v1/auth/signup` from 1,000 proxy IPs has no
token, so every request is refused in milliseconds and nothing is sent.
Changing IP does not help, and one solved token cannot be replayed.

It stops almost all of it, not all: paid CAPTCHA-solving services (about $1 to
$3 per 1,000) or real browsers sometimes get through. That makes each fake
signup cost money instead of being free, and the cap below catches the rest.

## The daily cap: a fuse for whatever gets past Turnstile

- A Redis counter per day (for example `auth_emails:2026-09-29`) goes up by one
  for every auth email sent.
- Under the cap: send as today. At the cap: no more signup codes that day, and
  the signup page says signups are busy, try again in a few hours.
- The counter starts from zero the next day.

The price is that real HRs signing up for the rest of that day are asked to
come back later. Without the cap, Resend's daily limit is reached instead and
**every** email stops (codes, resets, interview links), or the account is
suspended until their support restores it, which can take days.

Set the cap a few times above the busiest normal day and below Resend's daily
limit; early on that is about 50.

| Attacker | Stopped by |
| --- | --- |
| A plain script against the API | Turnstile, nothing is sent |
| Scripts from many IPs | Turnstile, which does not care about the IP |
| Paid CAPTCHA solving or real browsers | The cap: at most a day's allowance |
| One person clicking by hand | Today's per-IP and per-address limits |

## How the auth limits work

Recorded here because they were asked about, and they decide what the items
above are for. All counted in Redis (`backend/app/features/auth/rate_limit.py`).

| Limit | Value | Counted per |
| --- | --- | --- |
| Signup attempts | 5 an hour in prod (`SIGNUP_MAX_ATTEMPTS`, prod refuses more than 20), 500 in dev | IP address |
| Wrong passwords | 10 in 5 minutes | IP address |
| Resend code or reset request, signed out | 10 an hour | IP address |
| Emails of any kind to one address | 5 an hour | Email address |
| Wait between two codes of one kind | 1 minute | Email address |

- **Per IP, not per device.** Everyone behind one public address shares it: an
  office on one connection, or phones behind a mobile carrier's shared
  addresses. One laptop moving from Wi-Fi to mobile data gets a fresh allowance.
- **Signup counts attempts, not failures.** A taken address, a typo and a
  success all count, so trying addresses to see which exist costs the same as
  signing up.
- **Flooding one inbox is already stopped.** However many IPs are used, one
  address gets at most 5 emails an hour, and "Send a new code" only sends when
  a signup is waiting for that address.
- **Using up the site's email allowance is not.** That is the Turnstile and
  daily cap items in stage 2.

## Decisions

### Signing up with an address that already has an account

Decided 2026-09-28: **say it plainly**, and make login and forgot password
just as direct. Not built yet; tracked in stage 2.

**Today** the signup screen is the same whether the address is new or already
has an account, and the email tells them apart: a new address gets a 6-digit
code, an existing one gets a note saying it already has an account. Capital
letters do not matter: `email` is `citext`, so `Neeraj@gmail.com` is the same
account as `neeraj@gmail.com`, and no second account or code is made. But the
screen says "We've sent a 6-digit code" even when only the note was sent
(`frontend/src/features/auth/SignupPage.tsx:103`), which reads as wrong to the
person who already has an account.

How other products handle it:

| Approach | Used by | Trade-off |
| --- | --- | --- |
| Say it: "An account with this email already exists. Sign in?" (**chosen**) | GitHub, Amazon, most consumer apps | Clearest; anyone can check whether an address is registered, held back only by rate limits and a CAPTCHA |
| Same screen, the email explains (built today) | Banks, password managers, OWASP guidance | Nothing leaks and the owner hears of the attempt, but it confuses the person who already has an account |
| One email box, a code signs in or signs up | Notion, Slack, Linear | The question never comes up; suits apps without passwords, so a redesign here |

Why saying it is acceptable here:

- That an address uses an HR tool is worth little to an attacker.
- Checking addresses in bulk is what the per-IP limits and Turnstile are for,
  so Turnstile matters more once this is built.

What building it means:

- **Signup**: "An account with this email already exists. Sign in?" with a
  link to sign in. No code and no email are sent.
- **Login and forgot password say it too**, "No account with this email". Once
  signup says it, keeping those two vague protects nothing.
- The owner is no longer emailed when somebody tries to sign up with their
  address. That is the one thing given up.

### Database connections

Each process keeps its own pool: 5 connections open for reuse, and up to 5 more
opened in a rush and closed after (`backend/app/core/db.py:41`), so at most 10
per process. With one API and one worker that is at most 20 against
PostgreSQL's limit. A request that waits more than 30 seconds for a connection
fails. The worker runs 4 tasks at once, well inside its 10. Raise the pool only
when logs show requests waiting on it; each extra API copy adds 10 more.
