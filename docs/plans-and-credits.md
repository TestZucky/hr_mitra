# Plans, credits and limits

How an HR's plan decides what they can use: what each plan includes, how
usage is counted against it, and how the limits hold however many requests
and workers run at once.

**Status (2026-09-30).** There are **two plans and nothing else: Free and Pay
As You Scan.** Only Free is enforced today. Pay As You Scan replaces the
Weekly and 1-Day Boost plans (dropped 2026-09-30) and the earlier Pay As You
Go design; nothing below the "Today" section is built yet: it is the design
for billing (T33), which starts only once HR Mitra is live. There are two
environments, **local** (no limits, test payments) and **production** (the
numbers below, real payments). Decisions made so far are listed at the end.

## The plans

| | Free | Pay As You Scan |
| --- | --- | --- |
| Price | ₹0 | What the HR asks for: ₹10 a CV, ₹29 an AI phone screen (the call: its cost + ₹5) |
| Lasts | For good | For good: a grant never expires |
| CVs screened | 500 | As many as bought |
| Job openings | 10 | No limit (an opening costs almost nothing to run) |
| AI phone screens | 50 | As many as bought, plus a small buffer (below) |

Every plan includes the same product: bulk CV upload (100 at a time), the
PASS / REVIEW / REJECT shortlist ranking, candidate pipeline tracking and email
support.

**Why these two prices.** A CV screen costs us about ₹0.35 and an AI phone
screen about ₹24, for a call of up to 10 minutes
(`.claude/docs/cost-reduction-plan.md`). An opening is one model call on the
JD, so it is not charged. Charging for the two things that cost money, each
above its cost, means an HR who buys what they use never costs us money,
which the dropped Weekly and 1-Day Boost could not promise.

**The call price is its cost plus ₹5** (decided 2026-09-30): ₹24 estimated +
₹5 = ₹29. The ₹24 is an estimate (range ₹14 to ₹42); once real calls are
measured in production, the price moves to the measured cost + ₹5. A new price
applies to purchases made after it, never to calls already bought.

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
- **An opening counts when its form is saved, not when its JD is uploaded**
  (2026-10-05). A JD-first draft (`POST /jobs/drafts`) claims nothing; the
  claim is made by `POST /jobs/{id}/review`, when the HR saves the form read
  out of the JD, and 403 `FREE_JOB_LIMIT_REACHED` is answered there. A draft
  the HR walks away from uses up no opening (reading its JD is on the
  JD-upload rate meter instead). `POST /jobs`, the whole form at once (used by
  Duplicate), still claims at creation.
- **Deleting the account and signing up again, or a second address for the
  same inbox, lands on the same row**, with the numbers already on it.
- **A claim is one conditional `UPDATE`** (`used + n <= allowance`), so two
  requests at once cannot both fit. A CV batch claims its size and gives back
  what was rejected.

| Limit | Setting | Refused with |
| --- | --- | --- |
| CVs | `FREE_CV_ALLOWANCE` (500) | 403 `FREE_ALLOWANCE_EXHAUSTED`; a batch that does not fit is refused whole |
| Openings | `FREE_JOB_ALLOWANCE` (10) | 403 `FREE_JOB_LIMIT_REACHED`, on saving a draft's form or on `POST /jobs` |
| AI phone screens | `FREE_INTERVIEW_ALLOWANCE` (50) | No link is sent; a resend for a new candidate is 403 `FREE_INTERVIEWS_USED`. The HR is told before and on the overview. |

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

## Pay As You Scan

### Buying: the HR estimates, the grant holds the numbers

Before paying, the HR answers two questions on the billing page, and the page
works out what to buy:

| Question | Example | Default |
| --- | --- | --- |
| How many CVs do you expect? | 100 | none |
| What share will pass to an AI phone screen? | 10% | 10% for a new HR; their own past rate once they have 50 screened CVs |

```mermaid
flowchart LR
    Q["100 CVs, 10% pass"] --> C["AI phone screens =<br/>ceil(100 x 10%) = 10"]
    C --> P["price = 100 x ₹10 + 10 x ₹29<br/>= ₹1,290"]
    P --> G["grant: 100 CVs, 10 calls,<br/>buffer floor(10 x 20%) = 2"]
```

- **What is bought is numbers, not rupees**: a grant of 100 CVs and 10 AI
  phone screens. The price is worked out from them by the server, from its own
  price settings; the page's figure is only a preview.
- **The HR can change the call count by hand**, including buying calls alone
  (0 CVs, 10 calls) to send links to candidates waiting in the "no link sent"
  pile.
- **A grant never expires.** Several purchases are several grants, spent
  oldest first.
- **The estimate is kept on the grant** (`estimated_pass_pct`), to compare
  with what really happened.
- **One source for prices and the estimate.** Every screen that shows a
  price or suggests what to buy (the landing page's pricing card and time
  calculator, the billing page's estimator, and any "buy more" on the
  overview) takes the prices, the default pass rate and the estimate from
  `frontend/src/features/plan/payAsYouScan.ts`, never its own copy. Until
  billing is built that file mirrors the server; once it is, the server's
  settings (T33.3) are the truth, served to the page (`GET /billing/prices`,
  public), and the file only formats what the server says.

### The buffer: the only money we can lose

An estimate is a guess. If more candidates pass than the HR expected, a few
extra AI phone screens are given free: the **buffer**, 20% of the calls bought,
rounded down (10 calls bought, 2 free). After that, a passing candidate gets no
link and goes to the "no link sent" pile (PR #352), and the HR buys more calls
to send them.

```mermaid
flowchart TD
    S["Candidate passes the screening"] --> A{"A bought call left?<br/>(Free first, then grants, oldest first)"}
    A -->|yes| L["Link sent, call paid"]
    A -->|no| B{"Buffer left on a grant?"}
    B -->|yes| LB["Link sent, free<br/>(the capped loss)"]
    B -->|no| N["No link sent pile:<br/>'Buy 5 more calls to send links'"]
    N -->|calls bought| L
```

- **An honest estimate costs us nothing**: every CV and every call up to the
  estimate is paid for, at a price above its cost.
- **A wrong one costs at most the buffer**: 20% of the calls bought, about
  ₹24 each. Lowering the bar does not get around it: the limit counts calls,
  not the pass rate.
- **Learning from it.** The owner dashboard (T41) gets one panel: per grant,
  the estimated pass rate against the real one, and buffer calls used, which
  add up to the exact loss. It decides the default pass rate, whether to keep
  the buffer, and the call price. The buffer is a setting
  (`PAY_AS_YOU_SCAN_CALL_BUFFER_PCT`, 20), so 0 turns it off.

### Data

Free keeps its row in `free_plan_usage`, as today. A purchase adds a payment
and a grant.

```mermaid
erDiagram
    FREE_PLAN_USAGE ||--o{ PLAN_GRANTS : "the same person's grants"
    PAYMENTS ||--o| PLAN_GRANTS : "gives"
    PLAN_GRANTS ||--o{ APPLICATIONS : "paid for the CV"
    PLAN_GRANTS ||--o{ INTERVIEWS : "paid for the call"

    PLAN_GRANTS {
        uuid id PK
        varchar email_key "whose grant, as for free usage"
        uuid payment_id FK, UK "one grant per payment; null when the owner gives one"
        text plan "PAY_AS_YOU_SCAN"
        int cvs "bought"
        int ai_calls "bought"
        int ai_call_buffer "free on top, floor(ai_calls x 20%)"
        int cvs_used "claimed with a conditional UPDATE"
        int ai_calls_used "claimed the same way"
        int estimated_pass_pct "the HR's guess, kept to learn from"
        timestamptz created_at "spent oldest first"
    }
    APPLICATIONS {
        uuid cv_grant_id FK "null when Free paid"
    }
    INTERVIEWS {
        uuid call_grant_id FK "null when Free paid"
    }
```

- **The grant holds counters**, not a row per thing spent, claimed exactly as
  Free's are. Buffer calls used is `max(0, ai_calls_used - ai_calls)`, so it
  needs no column of its own.
- **The CV and the interview remember which grant paid**, so a CV that turns
  out unreadable, or a link never used, goes back to that grant and no other.

### Enforcing the limits: check and spend in one statement

Reading "9 of 10 used" and then writing 10 lets two workers both read 9 and
both spend. So there is no separate check: **the check is inside the
`UPDATE`**, the same way Free's claim works today (`claim_usage` in
`backend/app/features/hr_users/repository.py`):

```sql
UPDATE plan_grants
SET    ai_calls_used = ai_calls_used + 1
WHERE  id = :grant_id
  AND  ai_calls_used + 1 <= ai_calls + ai_call_buffer
RETURNING id;
```

A row back means the call is paid for; no row means no room. The row stays
locked until the transaction commits, so a second claim on the same grant
waits for the first and then sees its number. The claim, the link (or the
CV's application) and its `call_grant_id` (or `cv_grant_id`) are written in
that one transaction: either all of it happens or none of it.

An example: 100 CVs bought (all used), 10 calls, a buffer of 2, and 9 calls
spent when two candidates pass at the same moment:

```mermaid
sequenceDiagram
    participant A as Worker A (candidate 10 passes)
    participant B as Worker B (candidate 11 passes)
    participant DB as PostgreSQL (the grant row)

    Note over DB: ai_calls 10, buffer 2, ai_calls_used 9
    A->>DB: UPDATE ... ai_calls_used + 1 <= 12
    Note over DB: row locked by A
    B->>DB: UPDATE ... ai_calls_used + 1 <= 12
    Note over B,DB: B waits for the lock
    A->>DB: link + call_grant_id, COMMIT (used 10)
    DB-->>B: row back, used 11 (a buffer call)
    B->>DB: link + call_grant_id, COMMIT
    Note over DB: candidate 12 gets the last buffer call (12)<br/>candidate 13: no row back, "no link sent" pile
```

**Across several grants** (Free, then Pay As You Scan grants oldest first),
claims first try the bought calls on every grant (`ai_calls_used <
ai_calls`), and only then the buffers, so a buffer is never spent while a
bought call is left. Rows are always locked in one order (Free, then grants by
`created_at`, then `id`), so two claims never deadlock.

**A CV batch is claimed whole**: 30 CVs with 20 left is refused, with nothing
spent, as Free is today. A batch may be split across Free and several grants,
in one transaction.

Every way a limit could be overrun, and what stops it:

| Way | What stops it |
| --- | --- |
| Two CVs, or two passing candidates, at the same moment | The conditional `UPDATE` and its row lock |
| A batch bigger than what is left | Claimed whole, or refused whole |
| A retried request or a redelivered task | The claim is in the same transaction as the application or the link; a candidate with a live link gets no second one (`live_for`) |
| One link used for several calls | One call per link, as today |
| A very long call | The server hears every call and ends it at 10 minutes, so a call's cost is capped |
| Model calls for the interview questions before there is room | Room is looked at first, as today (`interviews/service.py`), and the claim is what holds |
| The HR lowers the bar so more pass | The limit counts calls, not the pass rate: calls run out sooner |
| A link never used, or an unreadable CV | Given back once, to the grant that paid (`ai_calls_used - 1`, `cvs_used - 1`), as Free does |

**When a call is counted: when its link is sent**, not when the candidate
joins. That reserves it, and it comes back if no call is ever started on the
link (it runs out, its opening is closed, or the HR decides first). A grant
never ends, so a returned call always has somewhere to go.

## Paying

The payment side, Dodo Payments and its checks, is in
[`payments-dodo.md`](payments-dodo.md), and what is sold at what price in
[`pricing-and-offer.md`](pricing-and-offer.md). In short: the server works out
the price from the numbers asked for, Dodo takes the money, and the grant is
created only once the server has confirmed the payment itself (a signed
webhook, then the payment fetched as succeeded for that amount). Never because
the browser says so.

## Keeping it honest

- Every grant, purchase, refund and given-back credit is written to the audit
  trail, like every other change.
- The owner (D19) can give a grant by hand, for a pilot customer, with no
  payment behind it.
- The HR's profile page shows what is left on each grant: "86 CVs, 7 AI phone
  screens (plus 2 spare)".

## Decided

1. **Two plans only: Free and Pay As You Scan** (2026-09-30). Weekly and the
   1-Day Boost are dropped, and the earlier Pay As You Go design (₹20 a CV with
   its call) is replaced.
2. **Prepaid, never billed afterwards** (2026-09-30): nothing is used that
   was not paid for first, apart from the buffer.
3. **The HR's estimate sets what is bought; what happens sets what is spent**
   (2026-09-30), with a capped buffer as the only loss, measured on the owner
   dashboard.
4. **Unreadable CVs give their credit back, on every plan** (2026-09-29).
   Built for Free (see "Today"); on Pay As You Scan the CV goes back to the
   grant that paid for it. A retry of one takes it again.
5. **Erasing a candidate gives nothing back**, on any plan.
6. **No refunds for now** (2026-10-02, replacing "an unused grant within 7
   days is refunded"): credits are prepaid and never expire. `/refunds` says
   so; a full refund and cancellation policy is written when the payment
   gateway is added.
7. **Prices are shown without GST, with a "+ GST" note**, once GST applies.
   While HR Mitra is not GST registered it cannot charge GST, so the price is
   the whole price and no note is shown.
8. **India and abroad, through Dodo Payments** (2026-10-07, replacing "India
   only at launch"). Dodo is the merchant of record, so it handles tax in
   every country. Prices follow the HR's country: INR in India, USD
   elsewhere ([`pricing-and-offer.md`](pricing-and-offer.md)).
9. **An AI phone screen whose link was never used comes back** to the grant
   that paid for it (2026-09-29).

## Still open

| Question | Why it matters |
| --- | --- |
| The measured cost of a call | Sets the call price (cost + ₹5); until then ₹29 rests on the ₹24 estimate, and a call nearer ₹42 would lose money. Dodo's fee (4.7 to 6.9% of a purchase in India) comes out of the ₹5 |
| A minimum purchase (₹500 and $10 proposed) | Dodo's fee has a fixed part per payment; very small ones are mostly fee |
| The buffer (20%) | Kept, cut or dropped once the dashboard shows how estimates compare |
