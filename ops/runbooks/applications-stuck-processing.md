# ApplicationsStuckProcessing

**A CV has been mid-screening for over half an hour.**

## What it means

A worker claimed the CV and then died, and the redelivery that should have
picked it up has not. The stream redelivers a message whose worker never
acknowledged it, so half an hour means that mechanism is not working either —
the row will sit there until somebody looks.

An HR sees "being screened" forever.

## What to look at

1. **Worker restarts.** A container that is being killed mid-task — out of
   memory is the usual reason, and a CV is read into memory to parse it.
2. **`worker_tasks_total{outcome="failed"}`**: if it is not rising, the task is
   not failing, it is *vanishing* — which is the claim-then-die case.
3. **The consumer group's pending list** in Redis: entries that were delivered
   and never acknowledged.

## What to do

- A restarted worker re-claims: `PROCESSING` is deliberately claimable, because
  it is what a dead worker leaves behind (T11.2a). Restarting the worker is the
  first thing to try.
- For a row that is still stuck afterwards, the HR-facing recovery already
  exists: **retry the screening** from the candidate page (T17.4). It is safe —
  the previous screening is kept, because the table is append-only.

## What not to do

- **Do not set the status back to UPLOADED by hand in the database.** The retry
  endpoint does exactly that, with the audit entry and the ownership check that
  a manual `UPDATE` does not have.
