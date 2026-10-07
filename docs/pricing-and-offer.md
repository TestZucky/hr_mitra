# Pricing and what we offer

What an HR can buy, at what price in India and abroad, what is free, and how
that compares with other products. How credits are counted and spent is in
[`plans-and-credits.md`](plans-and-credits.md); how a payment is taken is in
[`payments-dodo.md`](payments-dodo.md).

**Status (2026-10-07): a working draft for discussion.** The two prices per
unit in each market are agreed; everything under "Proposed" and "Decisions
open" is not. Nothing here is built: billing waits for the platform to be live
(T33).

## Agreed

- **Two things are paid for: a CV screened and an AI phone screen.**
  Everything else is free (see "What is free").
- **Prices follow the HR's country, never an opening's.** An HR in Pune hiring
  a chef in Dubai is an Indian customer paying in rupees. The opening's country
  sets the candidate's pay currency and the interviewer's voice, nothing about
  billing. The HR's country is `hr_users.country`.
- **Two price lists, INR in India and USD everywhere else:**

  | | India | Everyone else |
  | --- | --- | --- |
  | A CV screened: match %, reasons, verdict | **₹10** | **$0.25** |
  | An AI phone screen: a browser call of up to 10 minutes, scored, with transcript and recording | **₹29** | **$0.99** |

  India's call is its estimated cost plus ₹5 (2026-09-30). Abroad is **half
  the cheapest published price** (2026-10-07): Mokka's $0.49 a CV and $1.99 an
  interview. In Dodo, each product has a USD base price and one rule for India
  at the INR price; a buyer elsewhere sees the USD price in their own currency.
- **Credits are prepaid and never expire. No refunds for now** (2026-10-02).
- **Credit comes back** for an unreadable CV, a file that is not a CV, and an
  AI phone screen whose link was never used.

## What it costs us

At ₹96.5 to the dollar (7 October 2026):

| | Cost to us | Dodo's fee | Left, India | Left, abroad |
| --- | --- | --- | --- | --- |
| A CV | about ₹0.35 | 4.7 to 6.9% in India, 7.5 to 13% abroad | about ₹9 of ₹10 | about $0.21 of $0.25 |
| An AI phone screen (10 minutes) | about ₹24 ($0.25) | the same | about ₹3 of ₹29 | about $0.65 of $0.99 |

The Indian call is thin: a call that runs much past its estimated cost, or a
small purchase where Dodo's fixed fee weighs more, leaves almost nothing. The
10-minute cap on a call is what keeps it from losing money.

## What is free

On every plan, with no limit beyond the CVs and calls bought:

- Openings, as many as the HR needs (Free has a limit, see below).
- Reading the JD into requirements and filling in the opening's form.
- Pre-screen questions for each candidate.
- Changing an opening's bar, which re-screens nothing.
- Candidate pages, the funnel, the attention panel, and every email.

## Compared with other products

Published prices only, researched 2026-10-07; most products (HireVue, Paradox,
Apriora, InCruiter, Zinterview) quote only after a sales call. In rupees at
₹96.5 to the dollar:

| Product | How it is sold | Per CV | Per AI interview or call |
| --- | --- | --- | --- |
| **HR Mitra, India** | Pay per use | **₹10** | **₹29** |
| **HR Mitra, abroad** | Pay per use | **$0.25 (₹24)** | **$0.99 (₹96)** |
| Mokka | Usage-based, no monthly fee | $0.49 (₹47) | $1.99 (₹192) |
| Ribbon (AI voice screens) | $499 to $1,999 a month | not sold | $2.00 to $4.99 (₹193 to ₹481) |
| Classet (AI voice screens) | $700 a month for 50 | not sold | $14 in the bundle, $4 above it |
| Interviewer.AI | $199 to $399 a month | in the plan | $3.98 to $7.96 |
| CVViZ (CV screening) | $99 to $499 a month, or $25 a job | in the plan | not sold |
| AI interviews in India (Interviewer.AI, HirePro, iMocha) | Per assessment | | ₹500 to ₹2,000 |
| InCruiter (India) | Credit packs, deals from ₹1.5 lakh | | not published |

In India, HR Mitra's call is a twentieth of the cheapest AI interview, and few
products sell cheap per-CV screening and a voice call without a monthly fee.

## Proposed

### The free plan, the same everywhere

**50 CVs, 5 openings and 5 AI phone screens, once per person** at launch, the
plan from before the experimenting phase (it is 500, 10 and 50 until then). It
is enough to run one real opening end to end and hear the call, and costs us
about ₹137 a signup used in full (50 × ₹0.35 + 5 × ₹24).

### How to buy: packs, and any amount

Three packs bought in one click, with a small discount for the larger ones,
and Pay As You Scan's estimator for any other amount. Each pack is one
purchase and one grant, so `plans-and-credits.md` does not change.

| Pack | Contents | At list price | India | Abroad |
| --- | --- | --- | --- | --- |
| Starter | 50 CVs + 5 calls | ₹645 / $17.45 | **₹599** | **$15** |
| Growth | 200 CVs + 20 calls | ₹2,580 / $69.80 | **₹2,299** | **$59** |
| Agency | 1,000 CVs + 100 calls | ₹12,900 / $349 | **₹10,999** | **$279** |

Why packs: most HRs do not want to guess a pass rate before buying, a pack is
easier to show on the landing page, and a larger purchase makes Dodo's fixed
fee a smaller share. The estimator stays for anyone who wants it.

### A minimum purchase

**₹500 in India, $10 abroad.** Below it, Dodo's fixed part of the fee (15¢ in
India, 40¢ abroad) is most of what is left. ₹500 buys 50 CVs, or 30 CVs and 3
calls with a little over.

### Prices with GST or without

Dodo, as the seller, probably adds 18% GST for an Indian HR without a GSTIN.
Either the price shows "+ GST" (an HR pays ₹11.80 a CV), or the price includes
it (₹10 stays ₹10 and about ₹1.53 of it is tax). **Waits on Dodo's answer**
(`payments-dodo.md`).

## Decisions open

| Question | What it decides |
| --- | --- |
| The free plan at launch: 50 / 5 / 5, or larger while finding the first users? | Cost per signup, and how much an HR sees before paying |
| Packs plus any amount, or only the estimator? And the pack sizes and discounts above? | The billing page and the landing page's pricing card |
| A minimum of ₹500 and $10? | How much of a small purchase goes to fees |
| Prices with GST on top, or GST included? | What an Indian HR pays; waits on Dodo |
| A call stays capped at 10 minutes? | Whether a call can ever cost more than its price |
| Screening the same CVs again after a JD changes: free or charged? | Only matters once a published opening's JD can change; today it cannot |
| Teams: one HR per account, or seats and a shared balance for agencies later? | The account model; one HR per account today |
| The Indian call price, once a call's cost is measured | Stays cost + ₹5, or moves with what a call really costs |
