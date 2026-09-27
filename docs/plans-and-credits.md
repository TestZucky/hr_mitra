# Plans, credits and expiry

How an HR's plan decides what they can use: how much each plan includes, how
usage is counted against it, when a Weekly Boost runs out, and what happens to
work already under way when it does.

**Status (2026-09-27).** Only the **Free** plan is enforced today (PR #307).
**Weekly Boost** and **Pay As You Go** are on the landing page as "coming soon",
and nothing below the "Today" section is built yet: it is the design for
billing (T33). Decisions still open are listed at the end.

## The three plans

| | Free | Weekly Boost | Pay As You Go |
| --- | --- | --- | --- |
| Price | ₹0 | ₹299 | ₹20 per CV |
| Lasts | For good | 7 days from purchase | Until the balance is spent |
| CVs screened | 50 | 300 | One per ₹20 |
| Job openings | 5 | 10 | No limit |
| AI phone screens | 5 | 20 | Included for each CV that passes |

Why Weekly Boost has limits rather than "unlimited": an AI phone screen costs
about ₹12, so an unlimited week at ₹299 could cost more than it earns (see
`.claude/docs/cost-reduction-plan.md`).

## Today: the Free plan

Nothing is stored about a plan yet. Every limit is **counted from rows that
already exist**, so there is no second number to keep in step with them.

| Limit | Setting | Counted as | Refused with |
| --- | --- | --- | --- |
| CVs | `FREE_CV_ALLOWANCE` (50 in prod) | Every `applications` row the HR has, any status | 403 `FREE_ALLOWANCE_EXHAUSTED`; a batch that does not fit is refused whole |
| Openings | `FREE_JOB_ALLOWANCE` (5) | Every `jobs` row the HR has made, archived and closed included | 403 `FREE_JOB_LIMIT_REACHED` |
| AI phone screens | `FREE_INTERVIEW_ALLOWANCE` (5) | Every `interviews` row not replaced by a resend | No link is sent; a resend for a new candidate is 403 `FREE_INTERVIEWS_USED` |

Two things this counting does today that billing should decide on purpose:

- **An unreadable CV counts.** A CV that fails to read (`FAILED`) is still a
  row, so it uses one of the 50.
- **An erased candidate stops counting.** Erasure deletes the application row,
  so it gives that CV back to the allowance. The retention purge does not: it
  keeps the row and forgets the person.

## The design: grants and a usage ledger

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
        string plan "FREE, WEEKLY_BOOST, PAY_AS_YOU_GO"
        int cvs "how many this grant includes"
        int openings "null for no limit"
        int ai_calls "null when included per CV"
        timestamptz starts_at
        timestamptz ends_at "null for Free and Pay As You Go"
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

- **A grant is what the HR has been given**: the Free plan once per account, a
  Weekly Boost per purchase, and a Pay As You Go top-up per purchase (₹500
  buys 25 CVs).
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
    B -->|no| C{"A Weekly Boost live now,<br/>with room left?"}
    C -->|yes| W["Weekly Boost pays"]
    C -->|no| D{"Pay As You Go credit left?"}
    D -->|yes| P["Pay As You Go pays"]
    D -->|no| R["Refused: the HR is told<br/>which plan would allow it"]
```

- **Free first, then the week, then the wallet**, so the HR spends what
  expires soonest before what they paid for per CV.
- **Pay As You Go has no opening limit**, so once any credit has been bought,
  openings are never refused.
- **An AI call follows the CV it is for.** A CV paid for by Pay As You Go gets
  its call included, with no second charge. A CV paid for by Free or the week
  uses that grant's call allowance, and falls back to the order above if that
  is spent.
- **A batch is checked whole**, as today: a hundred CVs are accepted only if
  the grants together have room for all hundred, and then each CV is recorded
  against the grant that pays for it, in the order above.

## Weekly Boost: when it starts and when it ends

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

- **Seven full days from the moment the payment is confirmed**:
  `ends_at = starts_at + 7 days`, to the second, stored in UTC and shown in
  IST. Not "until Sunday": a week bought on Friday evening is still a week.
- **Buying another while one is live queues it.** The new week starts when the
  current one ends, so the HR never loses days by buying early.
- **Unused limits lapse** at `ends_at`. They do not roll over into the next
  week or into Free.
- **Ended is worked out, not written.** A grant is live when
  `starts_at <= now < ends_at`, checked each time it is asked, the way an
  interview link's expiry already is. No scheduled job has to run for a week
  to end.
- **A reminder email** the day before it ends, from the scheduler that already
  runs the nightly purge. Nothing else depends on that job.

### Work already under way when a week ends

| What | What happens |
| --- | --- |
| CVs accepted during the week | Screened, even if the screening finishes after `ends_at`. The CV was paid for when it was accepted. |
| Openings created during the week | Stay open. An opening is paid for once, when it is created. |
| AI call links already sent | Keep working until the link's own 10 days are up. |
| A candidate who passes after the week has ended | Their AI call is paid for by whatever grant has room **at that moment**, in the order above. If none has, no link goes, exactly as when Free runs out today, and the candidate page says to call them. |

## Pay As You Go: the balance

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

    HR->>App: Buy Weekly Boost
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
- **The provider** is still to be chosen. Razorpay is the usual choice for
  India (UPI, cards, GST invoices).

## Keeping it honest

- Every grant, purchase, refund and lapse is written to the audit trail, like
  every other change.
- The owner (D19) can give a grant by hand, for a pilot customer, with no
  payment behind it.
- The HR's profile page shows each live grant: what is left, and when a week
  ends.

## Open questions

1. **Unreadable CVs.** Should a CV that could not be read give its credit
   back? Today it counts. The recommendation is yes for paid grants: the HR
   got nothing for it.
2. **Erasure.** Should erasing a candidate give the CV back? Today it does, by
   accident of counting rows. With a usage ledger it would not, unless we
   choose to.
3. **Refunds.** A week bought by mistake, unused: refund within 24 hours?
4. **Top-up sizes** for Pay As You Go: ₹500, ₹1,000, ₹2,000?
5. **GST**: prices shown including or excluding 18%?
