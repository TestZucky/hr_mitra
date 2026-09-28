# Payments with Cashfree

How an HR buys a paid plan (Weekly or the 1-Day Boost) through Cashfree, and
how a payment becomes plan allowance they can spend. The plans themselves,
and how usage is counted against them, are in
[`plans-and-credits.md`](plans-and-credits.md); this is the payment side of
it. The work is T33 in the implementation plan.

**Status (2026-09-28): a plan, nothing built.** Cashfree details checked
against its documentation on this date (API version `2025-01-01`).

## What is being built

- **Two things to buy**, both prepaid and one-off (no subscriptions, no
  saved cards): Weekly (₹299, 7 days) and the 1-Day Boost (₹150, 24 hours).
- **Cashfree's hosted checkout**, opened from our page with its JS SDK. Card,
  UPI, net banking and wallets are Cashfree's; no card data ever touches our
  servers, which keeps us out of PCI scope.
- **A payment becomes a plan only when our server has confirmed it with
  Cashfree**, from a signed webhook or by asking Cashfree directly. Never from
  the browser coming back from checkout, which can be faked or lost.

## The flow

```mermaid
sequenceDiagram
    autonumber
    actor HR
    participant Web as Our page
    participant API as HR Mitra API
    participant DB as PostgreSQL
    participant CF as Cashfree

    HR->>Web: Buy Weekly
    Web->>API: POST /billing/orders {plan: WEEKLY, phone}
    API->>API: price from our own table, never from the page
    API->>DB: payment row, CREATED, our order id
    API->>CF: create order (amount, customer, return_url, notify_url), idempotency key
    CF-->>API: payment_session_id
    API-->>Web: payment_session_id
    Web->>CF: JS SDK checkout(paymentSessionId)
    HR->>CF: pays (UPI, card, net banking)
    par the webhook
        CF->>API: POST /billing/cashfree/webhook (signed)
        API->>API: check signature, timestamp, amount
        API->>DB: payment PAID and the grant, one transaction
        API-->>CF: 200
    and the return
        CF-->>Web: back to return_url
        Web->>API: GET /billing/orders/{id}
        API->>CF: get order (only while ours says CREATED)
        API->>DB: the same confirm, if the webhook has not yet
        API-->>Web: PAID and the plan, or still pending
    end
    API-->>HR: receipt email
```

**Confirm is one function, reached three ways**: the webhook, the return page
asking, and a sweep of orders left CREATED (the webhook can be lost or late).
Whichever gets there first creates the grant; the others find it done. It is
idempotent on the payment row, locked `FOR UPDATE`, and a grant has a unique
`payment_id`, so a payment can never give two plans.

## Cashfree, as used here

| What | Cashfree | Ours |
| --- | --- | --- |
| Create an order | `POST /pg/orders`, headers `x-client-id`, `x-client-secret`, `x-api-version: 2025-01-01`, `x-idempotency-key` | Server only. `order_id` is ours (`hrm_` + the payment's UUID hex, within Cashfree's 3 to 45 characters) |
| Required customer fields | `customer_id` (3 to 50), `customer_phone` (10 digits) | `customer_id` = the HR's id; **the phone is asked for at checkout**, since we do not hold one |
| Where to come back | `order_meta.return_url` (250 chars max), `notify_url` (HTTPS) | `https://<domain>/billing/return?order={order_id}`, `https://<domain>/api/billing/cashfree/webhook` |
| Order lifetime | `order_expiry_time`, ISO 8601 | 30 minutes; an abandoned order simply expires |
| Checkout | `https://sdk.cashfree.com/js/v3/cashfree.js`, `Cashfree({mode}).checkout({paymentSessionId})` | Modal checkout on the billing page |
| Is it paid? | `GET /pg/orders/{order_id}`, `order_status` of `ACTIVE`, `PAID`, `EXPIRED`, `TERMINATED` | Only `PAID` with the amount we set is paid |
| Webhook types | `PAYMENT_SUCCESS_WEBHOOK`, `PAYMENT_FAILED_WEBHOOK`, `PAYMENT_USER_DROPPED_WEBHOOK` (and refund webhooks) | Success confirms; failed and dropped are recorded |
| Webhook signature | HMAC-SHA256 of `x-webhook-timestamp` + the **raw** body, keyed with the client secret, base64, in `x-webhook-signature` | Checked before anything is parsed; timestamps older than 5 minutes refused |
| Delivery | At least once; default retries at 2, 10 and 30 minutes; a 200 stops them | Duplicates are expected and harmless (see "Confirm") |
| Refund | `POST /pg/orders/{order_id}/refunds`, `refund_id`, `refund_amount`, idempotency key, within 6 months | Owner only, from `/admin` |
| Environments | `sandbox.cashfree.com` and `api.cashfree.com` | `CASHFREE_ENV`; production refuses to start on sandbox keys |

## Data

```mermaid
erDiagram
    HR_USERS ||--o{ PAYMENTS : "pays"
    PAYMENTS ||--o| PLAN_GRANTS : "gives"
    FREE_PLAN_USAGE ||--o{ PLAN_GRANTS : "the same person's plans"

    PAYMENTS {
        uuid id PK "our order id is hrm_ + this"
        uuid hr_user_id FK "SET NULL on account deletion: the payment stays"
        varchar email_key "whose plan, as for free usage"
        text plan "WEEKLY, DAY_BOOST"
        int amount_paise "from our price table"
        text status "CREATED, PAID, FAILED, EXPIRED, REFUNDED"
        text cf_payment_id UK "Cashfree's, once paid"
        text phone "given at checkout, for Cashfree"
        timestamptz paid_at
        text invoice_number UK "once paid"
    }
    PLAN_GRANTS {
        uuid id PK
        varchar email_key "whose plan"
        uuid payment_id FK, UK "one grant per payment"
        text plan
        int cvs "included"
        int jobs "included"
        int ai_calls "included"
        int cvs_used "only goes up"
        int jobs_used "only goes up"
        int ai_calls_used "only goes up"
        timestamptz starts_at
        timestamptz ends_at "7 days or 24 hours on"
    }
```

- **A grant belongs to the person** (`email_key`), like free usage, so a
  deleted and remade account keeps a week it paid for, and aliases share it.
- **Payments outlive the account.** They are financial records: `hr_user_id`
  is set to NULL on deletion, and the row, its amount and its invoice number
  stay (GST records are kept for years). No CV or candidate data is in them.
- **Usage on a grant is counted the way free usage is**: counters that only go
  up, claimed with one conditional `UPDATE`.

## Spending across plans

```mermaid
flowchart TD
    A["A CV batch, an opening, or an AI call is due"] --> B{"Room left on Free?"}
    B -->|"yes, for all of it"| F["Free pays"]
    B -->|"some or none"| C{"Live paid plans with room?<br/>(the one ending first, first)"}
    C -->|"enough for the rest"| P["Free, then the paid plans, pay their parts"]
    C -->|"not enough"| R["Refused whole: the HR is told<br/>what is left and offered a plan"]
```

- **A batch is refused whole or accepted whole**, as today, but may be split
  across Free and paid plans, all in one transaction.
- **Claims lock rows in one order** (Free, then grants by `ends_at`, then id)
  so two requests never deadlock.
- The "allowance used" messages and the overview banner learn to say "Buy a
  Weekly plan" and link to the billing page, instead of "ask about a paid
  plan".

## Security

- **The amount comes from our price table** (in configuration, in paise), never
  from the page, and a webhook whose amount or currency differs is refused and
  alerted on.
- **Webhook**: signature on the raw body before parsing, a 5-minute timestamp
  window, then Cashfree's own `GET /pg/orders/{id}` before a grant is given.
  The endpoint takes no session and is rate limited per IP.
- **Keys** (`CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY`) are secrets like the
  OpenAI key; `prod_violations` refuses production with sandbox mode or without
  them, and refuses a sandbox deployment with production keys.
- **CSP**: `script-src` and `frame-src` add `https://sdk.cashfree.com` (and
  whatever Cashfree's modal needs, checked in sandbox), on the billing page
  only.
- Every payment state change and every grant is written to the audit trail.

## Before it can go live (not code)

- **A legal entity and a Cashfree merchant account.** Cashfree's KYC needs the
  business PAN, a bank account, and GST registration if we have it, and it
  reviews the website: pricing, terms, privacy, contact, and **a refund and
  cancellation policy page, which we do not have yet**.
- **GST**: whether ₹299 and ₹150 include 18% GST or it is added, whether to ask
  an HR for their GSTIN (for their input credit), and invoice numbering.
- **HTTPS on a real domain**, for `notify_url` and `return_url`. Locally,
  sandbox webhooks reach a laptop through a tunnel (for example `cloudflared`).
- Cashfree's fees per payment method, from our Cashfree account, so the plan
  margin in `cost-reduction-plan.md` includes them.

## Decisions still open

| Question | Why it matters |
| --- | --- |
| GST inclusive or on top? | The price on the page, and the invoice |
| Refunds: when, if ever? | A week half used; the refund policy page says this |
| Buying Weekly while one is live: queue it (as `plans-and-credits.md` says) or extend it? | What the HR expects to get |
| The phone number: required each purchase, or kept on the account? | Cashfree requires one; we hold none today |
| Enable purchases behind a flag first (owner only), then for everyone? | A safe first week in production |
