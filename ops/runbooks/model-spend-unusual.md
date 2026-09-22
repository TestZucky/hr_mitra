# ModelSpendUnusual

**Ten times yesterday's tokens at this hour, for half an hour.**

## What it means

Either a customer has started using the product properly, or something is
screening the same work over and over. This is a ticket, not a page — money,
not an outage — but it is worth answering the same day.

## What to look at

1. **`sum by (direction) (rate(llm_tokens_total[1h]))`** against the same panel
   a day earlier.
2. **`rate(worker_tasks_total[1h])`** beside it. Spend rising *with* tasks is
   usage; spend rising *without* them is a retry loop inside one task.
3. **Screenings per application.** More than a handful for one CV is the loop:
   the table is append-only, so the history is right there (T19.1).

## What to do

- **Usage**: nothing to fix. This is the number a per-resume price is set from
  (D10) — record what it actually cost.
- **A loop**: find which task, and stop the worker before fixing it. Tokens are
  spent whether or not the answer is usable, and the retries are what is
  spending them.

## What not to do

- **Do not turn down `SENTRY_SAMPLE_RATE` or the metrics to quieten it.** The
  cost is the model, and the instruments are how it was noticed at all.
