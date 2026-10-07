# Payments with Dodo Payments

How an HR, in India or abroad, buys Pay As You Scan (a number of CVs and AI
phone screens) through Dodo Payments, and how a payment becomes a grant they
can spend. The plans themselves, and how usage is counted against them, are in
[`plans-and-credits.md`](plans-and-credits.md). This is the payment side, the
alternative to [`payments-razorpay.md`](payments-razorpay.md). The work is T33
in the implementation plan.

**Status (2026-10-07): a proposal, nothing built, gateway not yet chosen.**
Billing still waits for the platform to be live. Details checked against Dodo
Payments' documentation and pricing page on this date.

## Why Dodo

Openings can be in 19 countries since 2026-10-07 (`app/core/countries.py`), so
HRs abroad are likely to follow. Razorpay alone cannot sell to them yet:
international payments are a separate activation it may not give an
unregistered individual, and exports need GST registration and a Letter of
Undertaking. Dodo removes both:

- **It accepts an individual** with no company registration or business tax
  ID: identity (KYC) with a government ID, then a bank account in the same
  name.
- **It is the merchant of record (MoR).** Dodo, not HR Mitra, is the seller to
  the HR. It works out, collects and files VAT, GST and sales tax in every
  country, so selling to an HR in Dubai or London needs no registration there
  and no export paperwork here.
- **India and abroad in one integration.** UPI, RuPay and Indian cards in INR,
  and cards and local methods in 80+ currencies elsewhere.
- **Our two price lists live on the product.** Localized Pricing sets a fixed
  price per country (₹10 a CV in India) over a base price in USD for everyone
  else (see "Prices" below).

What it costs is in "Fees", and it is the main thing against it.

## What is being built

- **One thing to buy, Pay As You Scan**, prepaid and one-off (no
  subscriptions, nothing billed afterwards), exactly as with Razorpay: a number
  of CVs and AI phone screens, never expiring. The estimator and the limits are
  in [`plans-and-credits.md`](plans-and-credits.md) and do not change.
- **Two Dodo products**, "CV screening" and "AI phone screen", each a one-time
  product priced per unit. An order is one checkout with both in its cart,
  each with a quantity.
- **Dodo's overlay checkout**, opened as a modal on our billing page. No card
  data touches our servers.
- **A payment becomes a grant only when our server has confirmed it**: a
  signed webhook, then Dodo's own record of the payment as `succeeded` for the
  amount we expect. Never because the browser says so.

## Prices

Two price lists, by **the HR's country** (`hr_users.country`, asked at signup),
never by an opening's country: an HR in Pune hiring a chef in Dubai is an
Indian customer paying in rupees. The opening's country decides the
candidate's pay currency and the interviewer's voice, nothing about billing.

| | India (INR) | Everyone else (USD) |
| --- | --- | --- |
| A CV screened | ₹10 | $0.25 |
| An AI phone screen | ₹29 (estimated cost + ₹5) | $0.99 |
| Free plan | the same allowances | the same allowances |

In Dodo, each product's **base price is in USD** and has **one
`by_country` rule: IN at the INR price**. Every other country falls back to the
USD base, shown in the buyer's own currency by Adaptive Currency, the buyer
paying the 2 to 4% conversion. More markets (AED for the Gulf) are one more
rule each, added only when one is worth it.

**What competitors charge** (researched 2026-10-07, published prices only;
most vendors only quote after a demo):

| Product | Price | Per AI interview | Per CV screened |
| --- | --- | --- | --- |
| Mokka, usage-based option | $0 a month base | $1.99 | $0.49 |
| Ribbon (AI voice screens) | $499 to $1,999 a month | $2.00 to $4.99, overage $2.50 to $4 | not sold |
| Classet (AI voice screens) | $700 a month for 50 | $14 in the bundle, $4 above it | not sold |
| Interviewer.AI | $199 to $399 a month | $3.98 to $7.96 | in the plan |
| CVViZ (CV screening) | $99 to $499 a month, or $25 a job | not sold | in the plan |
| AI interviews in India (Interviewer.AI, HirePro, iMocha, TheHireHub) | | ₹500 to ₹2,000 | |

HR Mitra's ₹29 call is about a fiftieth of an Indian AI interview's price, and
₹10 a CV is about a quarter of Mokka's. The closest model to ours is Mokka's
usage-based option, at $0.49 a CV and $1.99 an interview with no monthly fee.
**Decided 2026-10-07: abroad is half the cheapest published price, $0.25 a CV
and $0.99 a call** (Mokka's $0.49 and $1.99). A call costs us about $0.25
(₹24 at ₹96.5 to the dollar), so $0.99 covers a long call and Dodo's fee
abroad with room to spare. Indian prices stay as decided on 2026-09-30. The
same value as India in every currency (about $0.10 and $0.30) was weighed and
not taken: at a small purchase abroad Dodo's fee is 13%, which would leave
about ₹1 on a ₹29 call.

## The flow

```mermaid
sequenceDiagram
    autonumber
    actor HR
    participant Web as Our page
    participant API as HR Mitra API
    participant DB as PostgreSQL
    participant DD as Dodo Payments

    HR->>Web: 100 CVs, 10% pass: buy 100 CVs + 10 calls
    Web->>API: POST /billing/orders with cvs 100, ai_calls 10, estimated_pass_pct 10
    API->>API: expected amount from our own price list for the HR's country
    API->>DB: payment row, CREATED
    API->>DD: POST /checkouts, cart of both products with quantities,<br/>customer email, billing country, metadata with our payment id
    DD-->>API: session id, checkout URL
    API-->>Web: the checkout URL
    Web->>DD: overlay checkout
    HR->>DD: pays (UPI, card, local method)
    DD->>API: POST /billing/dodo/webhook, payment.succeeded (signed)
    API->>API: Standard Webhooks signature, timestamp fresh, webhook id not seen
    API->>DD: GET /payments/id: succeeded, our payment id, expected amount
    API->>DB: payment PAID and the grant, one transaction
    API-->>DD: 200
    Web->>API: GET /billing/orders/id, polled after the overlay closes
    API-->>Web: PAID, the grant
    API-->>HR: receipt email (Dodo also sends its invoice)
```

**Confirm is one function, reached two ways**: the webhook, and a sweep of
payments left CREATED that asks Dodo about each (a lost webhook). Unlike
Razorpay, the page sends nothing to verify: it only polls our own order until
the confirm has run. Whichever path gets there first creates the grant; the
other finds it done. It is idempotent on the payment row, locked `FOR UPDATE`,
and a grant has a unique `payment_id`, so a payment can never give two grants.

## Dodo Payments, as used here

| What | Dodo | Ours |
| --- | --- | --- |
| API and auth | Test `https://test.dodopayments.com`, live `https://live.dodopayments.com`; `Authorization: Bearer` with the API key | Server only; the key never reaches the page |
| Products | One-time products, price per unit, base currency, `pricing_mode` `by_country` for Localized Pricing, tax category digital or SaaS | "CV screening" and "AI phone screen", created once in each mode, their ids in configuration |
| Create a checkout | `POST /checkouts`: `product_cart` (`product_id`, `quantity`), `customer.email`, `billing_address.country`, `metadata`, `return_url` | `metadata` holds our payment id, the CVs and the calls; country is the HR's |
| Checkout | Hosted page, or the overlay (modal) on our page | The overlay, on the billing page |
| Payment states | `succeeded`, `failed`, `cancelled`, `processing`, `requires_*` | Only `succeeded`, with our metadata and the expected amount, is paid |
| Read a payment | `GET /payments/{payment_id}`: `status`, `total_amount` and `tax` in the smallest unit, `currency`, `metadata`, `product_cart`, `checkout_session_id` | What confirm trusts, never the webhook body alone |
| Webhook | Standard Webhooks: `webhook-id`, `webhook-timestamp`, `webhook-signature` (`v1,` + base64 HMAC-SHA256 of `id.timestamp.body` with the webhook key); retried up to 8 times over about a day, 30 s timeout | `payment.succeeded` confirms, `payment.failed` is recorded, `refund.succeeded` and disputes update; ids kept to drop repeats; a timestamp more than 5 minutes off is refused |
| Refund | From the dashboard or the API | Owner only, from `/admin` (no refunds is the policy, 2026-10-02) |
| Test and live | Separate keys and products in Test and Live mode | **Real money in production only**: production refuses test-mode configuration, every other environment refuses live (as for Razorpay) |

## Data

The design of [`payments-razorpay.md`](payments-razorpay.md) and
`plans-and-credits.md` stays: one `plan_grants` row per purchase, with its own
counters and 20% call buffer. **No credit ledger.** What changes is
`payments`, which records the currency and the provider's ids:

```mermaid
erDiagram
    HR_USERS ||--o{ PAYMENTS : "pays"
    PAYMENTS ||--o| PLAN_GRANTS : "gives"

    PAYMENTS {
        uuid id PK "sent to Dodo in metadata"
        uuid hr_user_id FK "SET NULL on account deletion: the payment stays"
        varchar email_key "whose grant, as for free usage"
        int cvs "asked for"
        int ai_calls "asked for"
        int estimated_pass_pct "the HR's guess"
        varchar currency "ISO 4217, INR or USD"
        int amount_minor "before tax, worked out by the server"
        int tax_minor "collected by Dodo, once paid"
        text status "CREATED, PAID, FAILED, REFUNDED"
        text provider "DODO"
        text provider_session_id UK "the checkout session"
        text provider_payment_id UK "once paid"
        timestamptz paid_at
    }
    PLAN_GRANTS {
        uuid id PK
        varchar email_key "whose grant"
        uuid payment_id FK, UK "one grant per payment"
        int cvs "bought"
        int ai_calls "bought"
        int ai_call_buffer "free on top, floor(ai_calls x 20%)"
        int cvs_used "claimed with a conditional UPDATE"
        int ai_calls_used "claimed the same way"
        timestamptz created_at "spent oldest first; never expires"
    }
    WEBHOOK_EVENTS {
        text event_id PK "webhook-id"
        timestamptz received_at
    }
```

- **The grant does not know the currency.** A CV is a CV wherever it was
  bought; only the payment records what it cost.
- **`provider`** keeps Razorpay possible later (option 2 below) without a
  second table.
- **No invoice number of ours.** Dodo is the seller, so the tax invoice is
  Dodo's, sent by Dodo. Our email is a receipt for the grant.

## Security

- **The amount comes from our price list**, for the HR's country, times the
  numbers asked for, never from the page. Dodo's product prices must match it:
  confirm compares the payment's `total_amount - tax` and `currency` with what
  the server expected, and **a mismatch gives no grant and raises an alert**.
  That also catches a buyer who picked another country at checkout to get the
  rupee price.
- **The webhook signature** is checked over the raw body, in constant time,
  with the timestamp no more than 5 minutes off, before anything else; the
  webhook id stops a replay. Then the payment is fetched from Dodo, so a
  forged body could never be enough.
- **The webhook** takes no session and is rate limited per IP; it answers 200
  once the confirm has committed (well inside Dodo's 30 s).
- **Keys** (`DODO_API_KEY`, `DODO_WEBHOOK_KEY`, the two product ids) are
  secrets like the OpenAI key. **Real payments happen in production only**:
  production refuses test-mode settings (or no keys while billing is on), and
  every other environment refuses live ones.
- **CSP**: `script-src` and `frame-src` add Dodo's overlay origins (checked
  in test mode), on the billing page only.
- Every payment state change and every grant is written to the audit trail.

## Fees

From Dodo's pricing page on 2026-10-07; no setup or monthly fee.

| Purchase | Dodo's fee | Razorpay's (about 2%) |
| --- | --- | --- |
| India, ₹500 | 4% + 15¢ (about ₹13): about ₹33, 6.6% | about ₹10 |
| India, ₹2,000 | about ₹93, 4.6% | about ₹40 |
| Abroad, $20, card outside the US | 4% + 40¢ + 1.5%: about $1.50, 7.5% | not available yet |

- **Payouts** are free at $1,000 or more and cost **$5 below it**, so payouts
  stay infrequent while revenue is small. Settle to the Indian bank account in
  INR: a USD SWIFT payout costs $25.
- **The fixed part of each fee** makes small purchases expensive, so **a
  minimum purchase** (₹500, or $10 abroad) is part of this proposal.
- At ₹10 a CV, ₹0.35 of cost and Dodo's 4.6 to 6.6% still leave most of the
  price. The call is thinner: on ₹29, Dodo's fee is ₹1.40 to ₹1.90 of its ₹5
  margin.

## Before it can go live (not code)

- **Ask Dodo whether it adds 18% GST to Indian buyers.** As the seller, it
  probably must, for an HR without a GSTIN. Through Razorpay, an unregistered
  seller charges no GST, so with Dodo the same purchase could cost an Indian
  HR 18% more. **This decides option 1 or 2 below.** Also ask whether tax-
  inclusive pricing keeps the HR's price at ₹10 (Dodo's tax then comes out of
  ours).
- **Check Dodo's Merchant Acceptance Policy** for HR and recruitment software
  and AI products.
- **A Dodo account as an Individual**: identity verification with a government
  ID, and a bank account in the same name. Dodo reviews the product: the site,
  pricing, terms, privacy and `/refunds`.
- **Income tax**: payouts are the owner's income until a business is
  registered, the same as with Razorpay. Dodo's sales are not ours for GST,
  which a CA should confirm.
- **HTTPS on a real domain** for the webhook; locally, test-mode webhooks
  reach a laptop through a tunnel (for example `cloudflared`).
- **Ask for the HR's country at signup** (a dropdown on the same list), so
  every account has a price list before billing starts.

## Options

| | What | For | Against |
| --- | --- | --- | --- |
| 1 | **Dodo for everyone** | One integration, abroad from day one, no tax work anywhere | 2 to 3 times Razorpay's fee in India; Indian HRs may pay 18% GST on top |
| 2 | **Razorpay in India, Dodo abroad** | Cheapest in India, no GST added there while unregistered | Two checkouts, two webhooks, two sets of keys |
| 3 | **Razorpay only**, as planned | Cheapest, already designed | India only until GST registration |

**Proposed: option 1 if Dodo confirms Indian buyers are not charged GST on
top (or a tax-inclusive price absorbs it acceptably); option 2 if they are.**
Either way, the `payments.provider` column and the one confirm function keep
the door open to the other.

## Decisions still open

| Question | Why it matters |
| --- | --- |
| Option 1, 2 or 3 | Waits on Dodo's answer about GST for Indian buyers |
| A minimum purchase: ₹500 and $10? | Dodo's fixed fee per payment makes small ones mostly fee |
| Purchases behind a flag first (owner only), then for everyone? | A safe first week in production |
