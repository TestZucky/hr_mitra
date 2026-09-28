# Production readiness

Status: **not ready for production** (review of 2026-09-28, after PR #336).
No cross-tenant access was found and the backend suite passed; what stands in
the way is below.

This is the one list of everything that has to happen before real HRs use
HR Mitra. When an item is done, tick it and name the PR. When a new one is
found, add it here in the section it belongs to.

Hosting is the one-VM plan in [cost-reduction-plan.md](cost-reduction-plan.md):
one e2-medium in Mumbai running the compose stack.

## Must fix before launch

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
  Needs an IAM signer for the prod service account.

### Deploy and infrastructure, open

- [ ] A prod compose file: no dev overrides, restart policies, memory limits
  per container.
- [ ] TLS in front of the app (nginx with a certificate).
- [ ] Migrations as a release step, run once before the new containers start.
- [ ] Database backups, and one restore actually tried.
- [ ] Grafana: anonymous access is on with the Admin role
  (`compose.yaml:479`). Turn it off, or keep Grafana off the public internet.
- [ ] Set `TRUSTED_PROXY_CIDRS` to nginx's address. Without it every request
  looks like it came from nginx, so each per-IP limit becomes a limit for the
  whole site: 5 signups an hour for everyone (`backend/app/core/http.py:26`).
- [ ] Alerts routed somewhere a person will see them.
- [ ] **Sentry set up.** Prod refuses to boot without `SENTRY_DSN`
  (`backend/app/core/config.py:400`). See "Sentry" below.

#### Sentry

Sentry is the error tracker: an unhandled error in the API, the worker or a
browser is reported with its stack trace, the request, the release and how
many people it hit, grouped into one issue however often it repeats. Both
sides are built in (T28.2): `sentry-sdk[fastapi]` in the backend and
`@sentry/react` in the frontend. Unset, nothing is sent, which is why local
reports nothing.

**No container.** Unlike Prometheus, which runs beside the app and pulls
`/metrics`, the Sentry SDK inside the app pushes each error over HTTPS to
sentry.io. Prometheus and Grafana say *that* the error rate went up; Sentry
says *which* error and where. Self-hosted Sentry is about 20 containers and
16 GB of RAM, far past the e2-medium, so use the hosted one.

Setting it up:

1. Sign up at sentry.io. The free Developer plan (one person, a few thousand
   errors a month) is enough for launch; check their pricing page for the
   current limits.
2. Make two projects, **Python (FastAPI)** and **React**, and copy each DSN.
3. `SENTRY_DSN` in the prod env of the API, worker and scheduler.
4. `VITE_SENTRY_DSN` as a **build argument** of the web image: Vite bakes it in
   at build time, so setting it on a running container does nothing.
5. Build with the commit hash, so errors group by the release that caused
   them: `GIT_SHA` for the backend image (prod refuses to boot while it is
   `unknown`) and `VITE_GIT_SHA` for the web image.
6. Set an alert rule in Sentry (email on a new issue) and throw one test error
   after the first deploy to see it arrive.

### Auth email abuse, open

Every auth limit today is per IP or per address, and nothing caps the site
total. Someone with many IP addresses can start signups for thousands of
made-up emails. Each one sends a code, which spends the Resend quota, and the
bounces can get the Resend account suspended or the domain sent to spam, after
which no real HR can sign up.

- [ ] **Cloudflare Turnstile** (free CAPTCHA) on signup, "Send a new code" and
  forgot password. None of the three has one today.
- [ ] **A global daily cap on auth emails**, for example 500 a day, after which
  new signups wait. Plus an alert on send volume: the one alert on emails today
  (`VerificationEmailsFailing` in `ops/alerts.yaml`) fires only when sends fail.
- [ ] Optional: refuse disposable email domains (mailinator and similar). A B2B
  product loses almost nothing by it.
- [ ] **Say whether an account exists**, on signup, login and forgot password.
  See the decision below; best shipped with Turnstile.

Planned for later, before prod goes public. Nothing is sent from local, so
neither matters until then. About a day of work for the two.

#### Turnstile: every signup proves it came from a real browser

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

#### The daily cap: a fuse for whatever gets past Turnstile

- A Redis counter per day (for example `auth_emails:2026-09-29`) goes up by one
  for every auth email sent.
- Under the cap: send as today. At the cap: no more signup codes that day, and
  the signup page says signups are busy, try again in a few hours.
- An alert when more than about 100 go out in an hour, so somebody looks.

Example of an attack that pays its way past Turnstile:

| Time | What happens |
| --- | --- |
| 10:00 | A normal day, the counter is at 12 real signups |
| 10:05 | About 1,000 fake signups an hour start |
| 10:10 | Over 100 in the hour, **the alert fires** |
| 10:35 | The counter reaches **500**, signup codes stop |
| 10:40 | Somebody looks, blocks the domain or lets the cap hold |
| Next day | The counter starts from zero |

The price is that real HRs signing up for the rest of that day are asked to
come back later. Without the cap the Resend account is suspended, and then
**every** email stops (codes, resets, interview links) until their support
restores it, which can take days.

Set the cap a few times above the busiest normal day; early on that can be as
low as 100.

| Attacker | Stopped by |
| --- | --- |
| A plain script against the API | Turnstile, nothing is sent |
| Scripts from many IPs | Turnstile, which does not care about the IP |
| Paid CAPTCHA solving or real browsers | The cap: at most a day's allowance, and the alert |
| One person clicking by hand | Today's per-IP and per-address limits |

## Known issues, not blocking

- [ ] The scheduler kicks each cron job about 12 times in the minute it is due.
  Older than the review.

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
  global cap items above.

## Decisions

### Signing up with an address that already has an account

Decided 2026-09-28: **say it plainly**, and make login and forgot password
just as direct. Not built yet; tracked under "Say whether an account exists"
above.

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
- Checking addresses in bulk is what the per-IP limits and Turnstile (above)
  are for, so Turnstile matters more once this is built.

What building it means:

- **Signup**: "An account with this email already exists. Sign in?" with a
  link to sign in. No code and no email are sent.
- **Login and forgot password say it too**, "No account with this email". Once
  signup says it, keeping those two vague protects nothing.
- The owner is no longer emailed when somebody tries to sign up with their
  address. That is the one thing given up.
- It saves very little email: an address gets at most 5 emails an hour
  already, so the "you already have an account" note seldom went out more than
  a few times.

### Database connections

Each process keeps its own pool: 5 connections open for reuse, and up to 5 more
opened in a rush and closed after (`backend/app/core/db.py:41`), so at most 10
per process. With one API and one worker that is at most 20 against
PostgreSQL's limit. A request that waits more than 30 seconds for a connection
fails. The worker runs 4 tasks at once, well inside its 10. Raise the pool only
when logs show requests waiting on it; each extra API copy adds 10 more.
