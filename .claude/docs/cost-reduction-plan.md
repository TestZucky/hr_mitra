# Cost reduction plan

Status: recorded 2026-09-27. **PR 1 (free plan limits) is built**; the VM
deployment (PR 2) and billing (T33) are not.

The goal is to run HR Mitra cheaply until there is real usage, without
rewriting anything, and to move back to managed services when revenue
justifies it.

## Why

The managed GCP setup planned for T27 (Cloud Run, Cloud SQL HA, Memorystore
HA) comes to about **$330 a month for prod** and **$175 a month for a GCP dev
environment** before any usage, because of the always-on worker and scheduler
and the high-availability database and Redis. That is too much before scale.

Prices checked on 2026-09-27 on the Google Cloud and OpenAI pricing pages.
USD, before 18% GST. About ₹88 to the dollar.

## Decisions

| Decision | Choice |
| --- | --- |
| Dev environment on GCP | **Dropped.** Dev stays the local compose stack (`make up`), which is what it already is. Own OpenAI key with a small cap (about $10 a month). |
| Prod hosting | **One e2-medium VM in Mumbai (asia-south1)** running the existing compose stack, instead of Cloud Run + Cloud SQL + Memorystore. |
| Free plan | **50 CVs, 5 openings, 5 AI phone screens.** |
| Paid plan (later) | **One, Pay As You Scan** (set 2026-09-30, replacing Weekly ₹299 and the 1-Day Boost ₹150 of 2026-09-28). The HR estimates CVs and a pass rate and buys that many **CVs at ₹1** and **AI phone screens at the call's cost + ₹5** (₹29 on the ₹24 estimate); prepaid, never expires, openings unlimited, plus a free buffer of 20% extra calls. Billing is not built (T33); until then the free limits simply stop further use, and the landing page shows it as "coming soon". These limits are for prod; **local has none**. |
| Shipping | **Two PRs:** free plan limits first, then the VM deployment and plan update. |

## Cost after the change

### Prod infrastructure: about $40 a month (≈ ₹3,500)

| Item | Monthly |
| --- | --- |
| e2-medium VM, Mumbai (2 shared vCPU, 4 GB) | $29.38 |
| 30 GB disk and daily snapshots | ~$5 |
| Static IP | ~$3.65 |
| GCS for uploaded files, egress | ~$1 to $2 |
| **Total** | **~$40** |

Dev: **$0** on GCP (local only), plus the small OpenAI dev key.

### AI cost per use (unchanged by the hosting choice)

| Unit | Cost |
| --- | --- |
| One CV screened (gpt-5.4-mini, about 2,600 tokens in, 430 out, measured) | ~$0.004 (≈ ₹0.35) |
| One opening's JD read | ~$0.004 |
| Pre-screen questions for one candidate | ~$0.006 (estimate) |
| Technical questions for one interview link (gpt-5.4-mini; reused on a resend) | ~$0.006 (estimate) |
| One completed AI phone screen, up to 10 minutes (GPT-Live `gpt-live-1` since 2026-10-03, one scoring call) | ~$0.52 (≈ ₹44): $0.05 a minute billed per second plus 15 s when a session opens, about $0.51 for a full call, and the scoring call. Earlier, on realtime mini: ~$0.28. Was ~₹12 at 5 minutes; a call that finishes early costs less |

How the plans are bought, counted and enforced:
[`docs/plans-and-credits.md`](../../docs/plans-and-credits.md).

### What each plan costs us

At the costs above (a CV ≈ ₹0.35, a 10-minute phone screen ≈ ₹24), and
Dodo Payments' fee at about 5 to 7% of a purchase in India (2026-10-07):

| Plan | Price | Cost to us | Margin |
| --- | --- | --- | --- |
| Free, used in full (50 CVs, 5 calls) | ₹0 | ~₹140 | -₹140 |
| Pay As You Scan, per CV | ₹10 | ~₹1.05 | +₹8.95 |
| Pay As You Scan, per call bought | ₹29 | ~₹26 | +₹3 |
| Pay As You Scan, per buffer call | ₹0 | ~₹24 | -₹24 |
| 100 CVs + 10 calls, estimate right | ₹390 | ~₹283 | **+₹107** |
| 100 CVs + 10 calls, both buffer calls used | ₹390 | ~₹331 | **+₹59** |

**Every bought unit makes money**, so an HR whose estimate is right, or high,
never costs us anything. The only loss is the buffer: at most 20% of the calls
bought, given free, which still leaves a grant in profit while the call is
near ₹24. The dropped Weekly and 1-Day Boost lost about ₹1,076 and ₹383 used
in full (recorded 2026-09-28); that loss was accepted for a month or two, and
Pay As You Scan (2026-09-30) replaces it.

**The risk left is the ₹24 itself**, an estimate still to be measured on real
calls (range ₹14 to ₹42). A call nearer ₹42 would make every call lose money
at ₹29. So **the call price follows the measured cost + ₹5**, set once real
calls are measured, and **revisited by the end of November 2026** together
with the buffer (kept, cut or dropped) and the estimator's default pass rate,
from the owner dashboard's estimate-against-actual panel (T33.9).

The free plan caps phone screens separately for the same reason.

## What we give up with one VM

- **No automatic failover.** If the VM stops, the app is down until it
  restarts (usually minutes). Acceptable before real scale.
- **We own backups.** Nightly `pg_dump` to GCS plus disk snapshots, with one
  restore tested before launch.
- **We own OS updates.** Container-Optimized OS or unattended upgrades.
- **Headroom.** 4 GB fits the app. Skip Prometheus and Grafana on the VM at
  first; logs and Sentry's free plan cover monitoring.
- **No shared staging.** Test locally, then deploy to prod.

The app is already built for managed services, so moving back later needs no
rewrite. The first thing to move when revenue allows is Postgres to Cloud SQL.

## PR 1: free plan limits (built)

| Change | Detail |
| --- | --- |
| 50 free CVs | Config only: `FREE_CV_ALLOWANCE=50` in prod (`backend/.env.prod.example`). Update the "500 in prod" line in `docs/architecture-detailed.md`. |
| 5 openings | New setting `FREE_JOB_ALLOWANCE` (default 5). Checked in `jobs/service.create`. Counts **every opening the account has ever made**, archived and closed included, so archiving frees nothing. Refused with 403 `FREE_JOB_LIMIT_REACHED` and a plain message; the create form already shows the API's message. |
| 5 AI phone screens | New setting `FREE_INTERVIEW_ALLOWANCE` (default 5). Counts links that were not replaced (status other than CANCELLED), so a resend costs nothing extra. In `interviews/service.invite_if_due`: past the limit, no link is sent and it is logged; the candidate still reaches the telephonic round. In `resend`: checked after the old link is cancelled; refused with 403 `FREE_INTERVIEWS_USED`. |
| Candidate page | The telephonic round card's "No interview link has been sent" note says why a link may be missing (no email address, or the free AI calls are used) and that the HR can call the candidate themselves. |
| Tests | Opening limit reached, archived openings still count; call limit reached skips the invite; a resend at the limit is allowed for a replaced link and refused for a new candidate. Tests that call `jobs/service.create` directly pass the new argument. |

## PR 2: prod on one VM

| Change | Detail |
| --- | --- |
| `compose.prod.yaml` | The existing services with prod settings; HTTPS in front of `web` (Caddy or nginx with Let's Encrypt); no seed, no dev tools; Prometheus and Grafana left out at first. |
| Backups | Nightly `pg_dump` to a GCS bucket with a retention window; daily disk snapshots. |
| Runbook | In `docs/environments.md`: create the VM, install Docker, secrets, first deploy, updating, restoring from a backup. |
| Plan update | **Done 2026-09-28**, ahead of the deploy: T27.2 (dev on GCP) is dropped and T27.3 is the single VM in the implementation plan, and every doc, the prod diagram in `docs/architecture-detailed.md` included, says local and prod only. |

## Also worth doing (not in the two PRs)

- **Per-address start limit on interviews.** `START_PER_IP = 20` an hour would
  block a campus or office drive where candidates share one address. Count
  starts per link and raise the per-address limit.
- **`TRUSTED_PROXY_CIDRS`** must be set on the VM too, or every candidate
  shares one address for rate limits.
- **Cheaper transcription.** OpenAI lists a transcription model at half
  Whisper's price ($0.003 a minute). Check that it returns the per-segment
  timestamps scoring needs before switching.
- **Measure the real cost of a phone screen** on the first calls; the ~$0.14
  figure is an estimate.
- **Cloud Run's 32 MiB request limit** stops mattering on a VM, but lower the
  50 MB CV batch cap if we ever return to Cloud Run.

## First release checklist

Added 2026-09-27. The hosting above is enough for a pilot (a handful of HRs,
a few thousand CVs a month, some AI calls): the call audio never touches the
VM. Nothing has been load-tested. What else the release needs:

### Needed before real users

| # | Item | Detail |
| --- | --- | --- |
| 1 | **The deploy (PR 2)** | The VM, the domain pointed at it, HTTPS, prod secrets in a root-only env file. The last two T29 items in VM form: a least-privilege database user, and **one real restore from a backup**. |
| 2 | **Free plan limits (PR 1)** | Without them every account gets 500 free CVs (today's prod setting) and unlimited AI calls. |
| 3 | **Landing page honesty** | The pricing card calls AI phone screening "Coming soon" though it is built and in the free plan (5 calls). The free plan should read "50 CVs, 5 openings, 5 AI calls". The paid plans stay "coming soon" until billing exists (T33). |
| 4 | **Privacy Policy and Terms** | The footer links are placeholders. We hold candidates' CVs and voice recordings (DPDP Act). A draft can be written from `docs/data-processing.md`; the final text needs a lawyer. |
| 5 | **Accounts and keys** | Prod OpenAI key with a spend limit and a usage tier that allows GPT-Live sessions (25 to 500 at once, by tier); Sentry (free plan); Resend's sending domain is already verified (T34). |
| 6 | **Basic monitoring** | With Prometheus and Grafana off the VM, the rules in `ops/alerts.yaml` do not run. At least a free Google Cloud uptime check on the site, plus Sentry for errors. |

### Needed if AI calls are in the release

| # | Item | Detail |
| --- | --- | --- |
| 7 | **Rate limits that see real addresses** | Set `TRUSTED_PROXY_CIDRS` on the VM, and relax `START_PER_IP` (20 interview starts per address per hour), which would block a campus or office drive. Count starts per link instead. |
| 8 | **Measure the real cost of a call** | The ~₹12 per completed call is an estimate; check it on the first real calls. |

### Decision still open: is the voice interview in Release 1?

The implementation plan still says Release 1 is CV screening only, with the
voice interview after the pilot. The interview is already built and merged
(PR #291), so the plan is out of date either way.

| Option | What it means |
| --- | --- |
| **Ship it in Release 1**, capped at 5 free calls | Items 7 and 8 become required. The landing page can advertise it honestly. |
| **Keep it off for Release 1** | Simpler and cheaper. Needs a small setting to switch the interview off, and the landing page keeps "coming soon". Turned on after the pilot. |

### Not needed for Release 1

- Billing (T33): the free allowance is how Release 1 ships, as
  already planned.
- High availability, Cloud SQL, a staging environment.

### Rough size

PR 1 small, PR 2 medium, landing page small. The legal text is the one piece
that can only be drafted here.

## When to move back to managed services

Move Postgres to Cloud SQL first, then the rest, when either of these is true:

- Paying customers need the product up without a person restarting it.
- Revenue covers the roughly $290 a month difference comfortably.
