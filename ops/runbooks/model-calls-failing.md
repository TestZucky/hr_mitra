# ModelCallsFailing

**More than a fifth of model calls have failed for ten minutes.**

## What it means

The screening engine **degrades rather than breaks** when the model is
unreachable: the rules still run, nothing is parsed out of the CV, and every
candidate comes back REVIEW with "a person should decide this one".

That is safe and useless. **No error reaches an HR**, no task fails, and the
product looks like it is working — this alert is the only thing that says
otherwise.

## What to look at

1. **`sum by (outcome) (rate(llm_calls_total[10m]))`** — `refused` is the
   provider answering with an HTTP error; `unreachable` is a timeout or a
   connection failure.
2. **The status in the log line.** 401 is a key problem — a rolled or revoked
   key — and is a deploy to fix. 429 is capacity. 5xx is theirs.
3. **The provider's status page**, for the 5xx case.

## What to do

- **401**: replace the key. Every CV screened while it was broken came back
  REVIEW and can be re-screened from the candidate page once it works (T17.4);
  the old screening is kept beside the new one.
- **429**: this product sends one call per CV per step and does not batch.
  Sustained 429s mean the account's limit, not a loop — check the spend panel
  before raising anything.
- **Provider outage**: nothing to do but wait. The CVs are screened, safely, as
  REVIEW. Consider telling the affected HRs that their REVIEW rate for the
  period is not the engine's real opinion.

## What not to do

- **Do not disable the LLM to stop the noise.** `LLM_PROVIDER=fake` answers from
  a script, and prod refuses to boot on it for that reason.
