# Payments with Razorpay

How an HR buys Pay As You Scan (a number of CVs and AI phone screens) through
Razorpay, and how a payment becomes a grant they can spend. The plans themselves,
and how usage is counted against them, are in
[`plans-and-credits.md`](plans-and-credits.md); this is the payment side of
it. The work is T33 in the implementation plan.

**Status (2026-09-28): a plan, nothing built.** Razorpay, because it accepts
an **individual, unregistered business** (personal PAN, Aadhaar, a bank
account in the same name, no GST), which Cashfree does not clearly offer; the
product is not yet a registered business. Details checked against Razorpay's
documentation on this date. **Updated 2026-09-30**: the only thing to buy is
Pay As You Scan; Weekly and the 1-Day Boost are dropped.

## What is being built

- **One thing to buy, Pay As You Scan**, prepaid and one-off (no
  subscriptions, no saved cards, nothing billed afterwards): the HR asks for a
  number of CVs and AI phone screens, and pays ₹10 a CV and ₹29 a call (the
  call's estimated cost + ₹5). A grant never expires. The estimator that suggests the
  numbers, and how the limits hold, are in
  [`plans-and-credits.md`](plans-and-credits.md).
- **Razorpay Checkout**, opened as a modal from our billing page. Card, UPI,
  net banking and wallets are Razorpay's; no card data ever touches our
  servers, which keeps us out of PCI scope.
- **A payment becomes a plan only when our server has confirmed it**: a
  signature checked with our secret, then Razorpay's own record of the order
  as paid for the amount we set. Never because the browser says so.

## The flow

```mermaid
sequenceDiagram
    autonumber
    actor HR
    participant Web as Our page
    participant API as HR Mitra API
    participant DB as PostgreSQL
    participant RZ as Razorpay

    HR->>Web: 100 CVs, 10% pass: buy 100 CVs + 10 calls
    Web->>API: POST /billing/orders {cvs: 100, ai_calls: 10, estimated_pass_pct: 10}
    API->>API: price = cvs x CV price + ai_calls x call price,<br/>from our own settings, never from the page
    API->>DB: payment row, CREATED
    API->>RZ: create order (amount in paise, INR, receipt = our id)
    RZ-->>API: order_... id
    API-->>Web: Razorpay order id, key id
    Web->>RZ: Checkout.js modal (order_id)
    HR->>RZ: pays (UPI, card, net banking)
    par the page
        RZ-->>Web: payment id, order id, signature
        Web->>API: POST /billing/orders/{id}/verify
        API->>API: HMAC-SHA256(order_id|payment_id, key secret) matches
        API->>RZ: fetch order: paid, our amount
        API->>DB: payment PAID and the grant, one transaction
        API-->>Web: the plan
    and the webhook
        RZ->>API: POST /billing/razorpay/webhook, order.paid (signed)
        API->>API: HMAC-SHA256(raw body, webhook secret), event id not seen
        API->>DB: the same confirm, if the page has not yet
        API-->>RZ: 200
    end
    API-->>HR: receipt email
```

**Confirm is one function, reached three ways**: the page's verify call, the
webhook, and a sweep of orders left CREATED (a closed tab or a lost webhook).
Whichever gets there first creates the grant; the others find it done. It is
idempotent on the payment row, locked `FOR UPDATE`, and a grant has a unique
`payment_id`, so a payment can never give two plans.

## Razorpay, as used here

| What | Razorpay | Ours |
| --- | --- | --- |
| API and auth | `https://api.razorpay.com/v1`, HTTP Basic with the key id and key secret | Server only; the key secret never reaches the page |
| Create an order | `POST /orders`: `amount` in paise, `currency` `INR`, `receipt` (40 chars max), `notes` | `receipt` = `hrm_` + the payment's UUID hex; `notes` hold the CVs, the calls and our payment id |
| Order states | `created`, `attempted`, `paid` | Only `paid`, for the amount we set, is paid |
| Checkout | `https://checkout.razorpay.com/v1/checkout.js` with `key` (the key id) and `order_id`; `prefill.email` | A modal on the billing page. **No phone is required** (it is optional prefill) |
| What the page gets back | `razorpay_payment_id`, `razorpay_order_id`, `razorpay_signature` | Sent to our verify endpoint, never trusted as it is |
| Payment signature | HMAC-SHA256 of `order_id + "|" + payment_id` with the key secret, hex | Checked in constant time, then the order fetched |
| Capture | A payment is `authorized`, then `captured`; deliver only once captured | **Auto-capture on** in the dashboard; confirm needs the order `paid` |
| Webhook | `X-Razorpay-Signature`: HMAC-SHA256 of the **raw** body with the webhook secret, hex; `X-Razorpay-Event-Id` unique per event; duplicates are expected | `order.paid` confirms, `payment.failed` is recorded, refund events update; event ids kept to drop repeats |
| Refund | `POST /payments/{payment_id}/refund`, full or partial | Owner only, from `/admin` |
| Test and live | Separate key pairs from the dashboard's Test and Live modes | **Real money in production only** (2026-09-28): production refuses a `rzp_test_` key, and every other environment (local) refuses a `rzp_live_` key |

## Data

```mermaid
erDiagram
    HR_USERS ||--o{ PAYMENTS : "pays"
    PAYMENTS ||--o| PLAN_GRANTS : "gives"
    FREE_PLAN_USAGE ||--o{ PLAN_GRANTS : "the same person's plans"

    PAYMENTS {
        uuid id PK "the receipt is hrm_ + this"
        uuid hr_user_id FK "SET NULL on account deletion: the payment stays"
        varchar email_key "whose plan, as for free usage"
        int cvs "asked for"
        int ai_calls "asked for"
        int estimated_pass_pct "the HR's guess"
        int amount_paise "worked out by the server"
        text status "CREATED, PAID, FAILED, REFUNDED"
        text razorpay_order_id UK
        text razorpay_payment_id UK "once paid"
        timestamptz paid_at
        text invoice_number UK "once paid"
    }
    PLAN_GRANTS {
        uuid id PK
        varchar email_key "whose plan"
        uuid payment_id FK, UK "one grant per payment"
        text plan "PAY_AS_YOU_SCAN"
        int cvs "bought"
        int ai_calls "bought"
        int ai_call_buffer "free on top, floor(ai_calls x 20%)"
        int cvs_used "claimed with a conditional UPDATE"
        int ai_calls_used "claimed the same way"
        int estimated_pass_pct "kept to learn from"
        timestamptz created_at "spent oldest first; never expires"
    }
    WEBHOOK_EVENTS {
        text event_id PK "X-Razorpay-Event-Id"
        timestamptz received_at
    }
```

- **A grant belongs to the person** (`email_key`), like free usage, so a
  deleted and remade account keeps a grant it paid for, and aliases share it.
- **Payments outlive the account.** They are financial records: `hr_user_id`
  is set to NULL on deletion, and the row, its amount and its invoice number
  stay. No CV or candidate data is in them.
- **Usage on a grant is counted the way free usage is**: counters claimed
  with one conditional `UPDATE`, so the limits hold however many workers run
  at once (see "Enforcing the limits" in
  [`plans-and-credits.md`](plans-and-credits.md)). An unreadable CV, or an
  AI phone screen link never used, goes back once to the grant that paid for
  it, as Free already does. Erasing a candidate gives nothing back.
- **Webhook event ids** are kept (and purged after 30 days) so a repeated
  delivery is answered 200 and ignored.

## Spending across plans

Free pays first, then Pay As You Scan grants, oldest first; a CV batch is
claimed whole or refused whole, and may be split across them in one
transaction. The rules, the buffer, and the lock order that keeps two claims
from deadlocking are in [`plans-and-credits.md`](plans-and-credits.md).

The "allowance used" messages, the overview banner and the "no link sent"
pile learn to say "Buy more CVs" or "Buy 5 more calls" and link to the billing
page with the numbers filled in, instead of "ask about a paid plan".

## Security

- **The amount comes from our prices** (in configuration, in paise, one for a
  CV and one for a call), times the numbers asked for, never from the page.
  The numbers have sensible bounds (at least one thing, at most a set
  maximum per order). An order fetched as paid for any other amount gives no
  grant and raises an alert.
- **Two signatures, two secrets.** The page's result is checked with the key
  secret; the webhook with the separate webhook secret. Both over the exact
  bytes, in constant time, before anything else. Razorpay's webhook signature
  carries no timestamp, so replays are stopped by the event id and by confirm
  being idempotent.
- **The webhook** takes no session and is rate limited per IP; it answers 200
  fast and does the work in the same transaction as the confirm.
- **Keys** (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`,
  `RAZORPAY_WEBHOOK_SECRET`) are secrets like the OpenAI key. **Real payments
  happen in production only**: production refuses to start with a `rzp_test_`
  key (or without keys when billing is on), and every other environment
  refuses to start with a `rzp_live_` key, so a laptop can never charge
  anybody.
- **CSP**: `script-src` adds `https://checkout.razorpay.com` and the modal's
  frame and API origins (checked in test mode), on the billing page only.
- Every payment state change and every grant is written to the audit trail.

## Before it can go live (not code)

- **A Razorpay account as an Individual / Unregistered business**: personal
  PAN, Aadhaar (DigiLocker) or passport, and a bank account in the same name.
  No GST certificate is asked for in that category. Razorpay reviews the
  website: pricing, terms, privacy, contact and **the refund and cancellation
  policy** (`/refunds`: "no refunds" since 2026-10-02; the full policy is
  written with the payment gateway).
- **GST**: registration is generally needed only past ₹20 lakh a year of
  turnover for services (₹10 lakh in some states); confirm with a CA,
  including the rules for online services sold across states.
- **Income**: money settles to a personal account and is the owner's taxable
  income until a business is registered (a sole proprietorship with Udyam is
  the cheap next step when limits or a current account need it).
- **HTTPS on a real domain**, for the webhook. Locally, test-mode webhooks
  reach a laptop through a tunnel (for example `cloudflared`).
- Razorpay's fees per payment method, from the account, so the prices in
  `plans-and-credits.md` include them.

## Decisions still open

| Question | Why it matters |
| --- | --- |
| A minimum order (for example ₹100) | Razorpay's fee is a share of each payment; very small ones are mostly fee |
| Enable purchases behind a flag first (owner only), then for everyone? | A safe first week in production |
| Invoices while unregistered: a plain receipt now, a GST invoice after registration? | What the HR can claim |

Decided 2026-09-29, **changed 2026-10-02: no refunds for now** (credits
never expire); was: an unused grant bought by mistake is refunded within 7
days; prices are shown without
GST with a "+ GST" note once registered, and as the whole price before.

## International customers (not at launch)

HR Mitra sells in India only at launch: INR prices, Indian payment methods.
**Dodo Payments, a merchant of record, is proposed for this
([`payments-dodo.md`](payments-dodo.md), 2026-10-07)**: it would take on the
tax work below. Selling abroad through Razorpay instead needs:

- **Razorpay international payments**, a separate activation Razorpay reviews,
  and may not grant to an individual, unregistered account. Foreign cards
  settle in INR, and each payment needs its purpose recorded for the bank
  (a Foreign Inward Remittance Certificate), which Razorpay provides.
- **GST: an export of services, charged at 0%.** A customer abroad who pays in
  foreign currency is not charged Indian GST. Once registered, exports need a
  Letter of Undertaking (LUT) filed each year to stay at 0% without paying
  and claiming back. Confirm with a CA, including whether HR Mitra counts as
  an online information service (OIDAR) for this.
- **Their tax, not ours, for businesses**: an HR buying for a company abroad
  usually accounts for their own VAT or sales tax (reverse charge). Selling to
  individuals in the EU or UK can make us liable for their VAT; avoid it by
  selling to businesses only.
- **Product**: prices in USD, times shown in the HR's time zone rather than
  IST, and a privacy review for candidates in the EU (GDPR).
