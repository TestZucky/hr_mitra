# Plans, credits and expiry

How an HR's plan decides what they can use: how much each plan includes, how
usage is counted against it, when a paid plan runs out, and what happens to
work already under way when it does.

**Status (2026-09-28).** Only the **Free** plan is enforced today. **Weekly**
and the **1-Day Boost** are on the landing page as "coming soon", and nothing
below the "Today" section is built yet: it is the design for billing (T33).
**Pay As You Go is set aside for now** (2026-09-28); its design is kept below
for when it comes back. Decisions made so far are listed at the end.

## The plans

These are the numbers in production, the only deployed environment. **Local
(`docker compose` on a laptop) has no limits**, for testing: see "Local" below.

| | Free | Weekly | 1-Day Boost |
| --- | --- | --- | --- |
| Price | ₹0 | ₹299 | ₹150 |
| Lasts | For good | 7 days from purchase | 24 hours from purchase |
| CVs screened | 50 | 500 | 150 |
| Job openings | 5 | 10 | 10 |
| AI phone screens | 5 | 50 | 20 |

Every plan includes the same product: bulk CV upload (100 at a time), the
PASS / REVIEW / REJECT shortlist ranking, candidate pipeline tracking and email
support.

Why the paid plans have limits rather than "unlimited": an AI phone screen
costs about ₹12, so an unlimited plan could cost more than it earns (see
`.claude/docs/cost-reduction-plan.md`).

## Today: the Free plan

Usage is **claimed against a counter that only goes up**, one row per person
in `free_plan_usage`, keyed by a hash of the email address in one normal form
(lower case, `+suffix` and Gmail's dots dropped). So:

- **Erasing a candidate gives nothing back**, and neither does archiving an
  opening or replacing an interview link that was started.
- **An AI phone screen is paid for when its link is sent, and given back if
  no call is ever started on it** (2026-09-29): the link runs out (an hourly
  sweep), its opening is closed, or the HR decides before the call. Once per
  link (`interviews.allowance_released_at`). A call that was started is a paid
  session and stays spent, however it ended. Replacing an unused link moves
  its screen to the new one, so that is free too.
- **Deleting the account and signing up again, or a second address for the
  same inbox, lands on the same row**, with the numbers already on it.
- **A claim is one conditional `UPDATE`** (`used + n <= allowance`), so two
  requests at once cannot both fit. A CV batch claims its size and gives back
  what was rejected.

| Limit | Setting | Refused with |
| --- | --- | --- |
| CVs | `FREE_CV_ALLOWANCE` (50) | 403 `FREE_ALLOWANCE_EXHAUSTED`; a batch that does not fit is refused whole |
| Openings | `FREE_JOB_ALLOWANCE` (5) | 403 `FREE_JOB_LIMIT_REACHED` |
| AI phone screens | `FREE_INTERVIEW_ALLOWANCE` (5) | No link is sent; a resend for a new candidate is 403 `FREE_INTERVIEWS_USED`. The HR is told before and on the overview. |

**An unreadable CV gives its CV back** (decided 2026-09-29): a file with no
text in it (the REVIEW that says "open the file yourself"), a file that is
gone, a CV the worker gave up on, or a duplicate found only once it was placed
in an opening. The HR got nothing for it. **Retrying one of those takes the CV
again**, and is refused with 403 `FREE_ALLOWANCE_EXHAUSTED` when none are
left, so failing once does not make every retry free.

### Local

`compose.override.yaml`, which only local `docker compose` reads, sets all
three allowances to 100000, so nothing on a laptop stops at a limit. CI and
prod use `compose.yaml` and the numbers above. A value
in `.env` still wins, to test a limit on purpose.

## The design: grants and a usage ledger

> **Updated by [`payments-razorpay.md`](payments-razorpay.md) (2026-09-28)**:
> a grant keeps counters that only go up (`cvs_used`, `jobs_used`,
> `ai_calls_used`), claimed like free usage, rather than a usage row per
> thing, and belongs to the person (`email_key`). The rules below for which
> grant pays and when a plan ends still hold.

Counting rows works for one permanent allowance. It cannot answer "how much of
*this week* is used", so billing adds two tables.

```mermaid
erDiagram
    hr_users ||--o{ plan_grants : "is given"
    plan_grants ||--o{ usage : "is spent by"
    payments ||--o| plan_grants : "pays for"
    hr_users ||--o{ payments : "makes"

    plan_grants {
        uuid id
        uuid hr_user_id
        string plan "FREE, WEEKLY, DAY_BOOST (PAY_AS_YOU_GO later)"
        int cvs "how many this grant includes"
        int openings "null for no limit"
        int ai_calls "null when included per CV"
        timestamptz starts_at
        timestamptz ends_at "7 days or 24 hours on; null for Free"
        uuid payment_id "null for Free and for grants given by the owner"
    }
    usage {
        uuid id
        uuid grant_id
        string kind "CV, OPENING, AI_CALL"
        uuid subject_id "the application, job or interview"
        timestamptz at
    }
    payments {
        uuid id
        uuid hr_user_id
        string provider_payment_id "unique"
        int amount_paise
        string status
    }
```

- **A grant is what the HR has been given**: the Free plan once per person,
  and a Weekly or a 1-Day Boost per purchase. (A Pay As You Go top-up per
  purchase, when it comes back.)
- **A usage row is one thing spent**, recorded against the grant that paid for
  it. `(kind, subject_id)` is unique, so a retried request or a redelivered
  task can never spend twice for the same CV, opening or call.
- **What is left on a grant is its limit minus its usage rows.** Still counted,
  not stored, as the Free plan is today.

### Which grant pays

When something is used, the grants are tried in this order, and the first one
with room pays:

```mermaid
flowchart TD
    A["A CV is uploaded, an opening is created,<br/>or an AI call is due"] --> B{"Room left on the Free grant?"}
    B -->|yes| F["Free pays"]
    B -->|no| C{"A Weekly or 1-Day Boost live now,<br/>with room left? (the one ending first)"}
    C -->|yes| W["That plan pays"]
    C -->|no| R["Refused: the HR is told<br/>which plan would allow it"]
```

- **Free first, then the paid plan that ends soonest**, so the HR spends what
  expires first. A 1-Day Boost bought during a week is used before the week.
- **An AI call is paid by whichever grant has room when it is due**, in the
  order above, not necessarily the one that paid for the CV.
- **A batch is checked whole**, as today: a hundred CVs are accepted only if
  the grants together have room for all hundred, and then each CV is recorded
  against the grant that pays for it, in the order above.

## Weekly and 1-Day Boost: when they start and when they end

```mermaid
stateDiagram-v2
    state "Used up" as UsedUp
    [*] --> Live: payment confirmed (starts_at = now)
    [*] --> Queued: bought while another week is live
    Queued --> Live: the earlier week ends
    Live --> UsedUp: every limit reached
    Live --> Ended: ends_at passes
    UsedUp --> Ended: ends_at passes
    Ended --> [*]: anything unused lapses
```

- **From the moment the payment is confirmed**: `ends_at = starts_at + 7
  days` for Weekly and `+ 24 hours` for a 1-Day Boost, to the second, stored
  in UTC and shown in IST. Not "until Sunday": a week bought on Friday evening
  is still a week.
- **Buying the same plan again while one is live queues it.** The new one
  starts when the current one ends, so the HR never loses time by buying
  early. A 1-Day Boost bought during a week runs alongside it.
- **Unused limits lapse** at `ends_at`. They do not roll over into the next
  week or into Free.
- **Ended is worked out, not written.** A grant is live when
  `starts_at <= now < ends_at`, checked each time it is asked, the way an
  interview link's expiry already is. No scheduled job has to run for a week
  to end.
- **A reminder email** the day before it ends, from the scheduler that already
  runs the nightly purge. Nothing else depends on that job.

### Work already under way when a plan ends

| What | What happens |
| --- | --- |
| CVs accepted while the plan was live | Screened, even if the screening finishes after `ends_at`. The CV was paid for when it was accepted. |
| Openings created while it was live | Stay open. An opening is paid for once, when it is created. |
| AI call links already sent | Keep working until the link's own 10 days are up. A link that runs out, or is cancelled, with no call started gives its screen back to the grant that paid for it **only while that grant is still live**; once the plan has ended there is nothing to give it back to, and it lapses (decided 2026-09-29). |
| A candidate who passes after it has ended | Their AI call is paid for by whatever grant has room **at that moment**, in the order above. If none has, no link goes, exactly as when Free runs out today, and the candidate page says to call them. |

## Pay As You Go: the balance (set aside, 2026-09-28)

- **Prepaid**: the HR tops up (for example ₹500 for 25 CVs) and each accepted
  CV spends ₹20 of it. No postpaid invoices, and nothing is charged that was
  not paid first.
- **It does not expire.** A balance bought in March still screens CVs in
  June.
- **A CV and its call are one charge.** When a Pay As You Go CV passes, its AI
  call is recorded against the same grant at no extra cost.

## Paying

```mermaid
sequenceDiagram
    actor HR
    participant App as HR Mitra
    participant PG as Payment provider
    participant DB as PostgreSQL

    HR->>App: Buy Weekly
    App->>PG: create an order (₹299)
    PG-->>HR: checkout
    HR->>PG: pay
    PG->>App: webhook: payment captured (signed)
    App->>App: check the signature
    App->>DB: payment row (provider id unique), then the grant
    App-->>HR: plan live, email receipt
```

- **The grant is created from the provider's webhook**, never from the
  browser's "payment done" redirect, which can be faked or lost.
- **Idempotent**: the provider's payment id is unique, so a webhook delivered
  twice creates one grant.
- **The provider is Razorpay** (decided 2026-09-28, over Cashfree, because it
  accepts an individual, unregistered business): Razorpay Checkout, signed
  payments and webhooks, the payment flow and its checks in
  [`payments-razorpay.md`](payments-razorpay.md).

## Keeping it honest

- Every grant, purchase, refund and lapse is written to the audit trail, like
  every other change.
- The owner (D19) can give a grant by hand, for a pilot customer, with no
  payment behind it.
- The HR's profile page shows each live grant: what is left, and when a week
  ends.

## Decided (2026-09-29)

1. **Unreadable CVs give their credit back, on every plan.** Built for Free
   (see "Today"); on a paid plan the CV goes back to the grant that paid for
   it (its `cvs_used` goes down by one). A retry of one takes it again.
2. **Erasing a candidate gives nothing back**, on any plan. The counters only
   go up, so this is already how the grants work.
3. **Refunds: an unused plan bought by mistake is refunded.** The `/refunds`
   policy already covers it, and more: unused within 7 days.
4. **No Pay As You Go top-up sizes.** Pay As You Go stays set aside.
5. **Prices are shown without GST, with a "+ GST" note**, once GST applies.
   While HR Mitra is not GST registered it cannot charge GST, so the price is
   the whole price (₹299, ₹150) and no note is shown. After registration the
   price stays the same and 18% is added at checkout, with a GST invoice.
6. **India only at launch.** Prices are in INR and Razorpay takes Indian
   payment methods only. Selling abroad is revisited after GST registration:
   see "International customers" in [`payments-razorpay.md`](payments-razorpay.md).
7. **An AI phone screen whose link was never used comes back** (expired, or
   cancelled before any call started), to the grant that paid for it, while
   that grant is live. Built for Free, which never ends; a Weekly or 1-Day
   Boost screen sent on its last day keeps working after it ends, and lapses
   unused.
