# Production readiness

Status: **live at https://hrmitra.online since 2026-10-01** for the test with
1 or 2 accounts (stage 1). Not yet for posting publicly: stage 2 is open.
(Review of 2026-09-28, after PR #336; refined 2026-09-30 for a solo,
low-scale start.)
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
| OpenAI: voice interview (GPT-Live `gpt-live-1`, 10 min, since 2026-10-03) | ~₹44 per call | Same limit |
| Dodo Payments (once billing is live; on hold) | 4% + 15¢ per payment in India, 4% + 40¢ + 1.5% abroad; no monthly fee; $5 per payout under $1,000 | None needed |

Example: 5 HRs each screening 100 CVs and running 10 voice interviews is about
₹175 of screening plus ₹1,200 of calls, roughly ₹1,375 of OpenAI. A realistic
first month is **₹3,000 to ₹5,000** in total.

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

### Code, fixed (2026-09-30)

- [x] **Prod could not boot**: `STORAGE_SIGNER` only accepted `dev-key`.
  `STORAGE_SIGNER=iam` signs download links through the IAM Credentials API
  as the VM's service account, keyless. PR #373.

### Deploy, built (2026-09-30), run once on the VM

`compose.prod.yaml`, `ops/caddy/Caddyfile`, `ops/prod/deploy.sh`,
`ops/prod/backup.sh`, `.env.prod.example` and the runbook
[`docs/deploy-prod.md`](../../docs/deploy-prod.md). The whole stack was booted
locally with prod settings (HTTPS through Caddy, migrations, health, a
signup, a forged `X-Forwarded-For` ignored).

- [x] **`compose.prod.yaml`**: api, worker, scheduler, web, db, redis and
  Caddy; restart policies; memory limits for 2 GB; no emulator, seed,
  Prometheus or Grafana.
- [x] **HTTPS with Caddy**: certificate fetched and renewed by itself;
  `www` redirects.
- [x] **`TRUSTED_PROXY_CIDRS`**: fixed in the compose file to the web
  container's address; nginx trusts only Caddy's.
- [x] **Migrations in the deploy steps**: `ops/prod/deploy.sh` migrates before
  starting the new containers.
- [x] **Backups**: `ops/prod/backup.sh` nightly from cron at 03:00 IST into
  `hrmitra-prod-backups` (14-day lifecycle). **Restore tried 2026-10-01**: the
  newest dump restored into a scratch database matched prod (accounts,
  11 tables, migration head).
- [ ] **Sentry**: both projects made and DSNs in hand; open until the test
  event arrives from prod (runbook step 5).
- [ ] **Knowing it is down**: the uptime check, made in the console (runbook
  step 7).

### Accounts (yours, no code)

- [x] Google Cloud project `hrmitra` (2026-09-30). The budget, VM, static IP
  and buckets are made by runbook steps 1 and 2.
- [x] Domain `hrmitra.online`. Its A records are runbook step 3.
- [x] A prod OpenAI key. Its hard limit is runbook step 1.
- [x] Sentry projects `hr-mitra-api` and `hr-mitra-web`, DSNs in hand.
- [x] Resend: the sending domain is already verified (T34).

## Stage 2: before posting it publicly

Once the link is public, a script can start thousands of signups. Each one
sends a code, which on Resend's free plan uses up the 100 a day and blocks
every other email (interview links included), and bounces can get the account
suspended. Nothing here costs money; about a day of work for the first two.

- [x] **Cloudflare Turnstile** (free CAPTCHA) on signup, "Send a new code"
  (signed out) and forgot password (2026-10-01): `app/core/turnstile.py`, the
  `HumanCheck` widget, 422 `HUMAN_CHECK_FAILED` on a failed check. Prod
  refuses to boot without `TURNSTILE_SECRET_KEY`. Fails open if Cloudflare
  cannot be reached, logged; the daily cap below is the fuse for that.
- [x] **A global daily cap on auth emails** (2026-10-01): `AUTH_EMAIL_DAILY_CAP`,
  50 in prod, per UTC day. Counts signup codes, "account exists" notes and
  reset codes, only when one is really sent; owners' sign-in codes, welcomes
  and interview links are not counted and keep going out. Past it the three
  forms answer 429 `AUTH_EMAILS_PAUSED` ("try again in a few hours"), checked
  before any lookup so it says nothing about an address.
- [x] **Say whether an account exists** (2026-10-01), on signup (409
  `ACCOUNT_EXISTS`, nothing emailed, with links to sign in or reset), login
  and forgot password (`NO_ACCOUNT`, with a link to sign up). Shipped after
  Turnstile, as decided. The "you already have an account" email is gone.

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
| Paid plans and billing (T33, Dodo Payments) | After the pilot, per [`docs/payments-dodo.md`](../../docs/payments-dodo.md) |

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
just as direct. **Built 2026-10-01**; the "Today" paragraph below describes
what it replaced.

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
