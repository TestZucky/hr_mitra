# ScreeningBacklogStale

**CVs have been waiting to be screened for more than ten minutes.**

## What it means

Uploads are landing and nothing is picking them up. The API is fine — it took
the files and wrote the rows — so **nobody will report this**: an HR sees "being
screened" and waits.

This is the alert that exists because a dead worker is silent. It raises no
errors and finishes no tasks; without this gauge the graphs look like a quiet
afternoon.

## What to look at

1. **Is the worker running?** It is a separate service from the API and can be
   down on its own.
2. **Its metrics port** (`:9100`): if `worker_tasks_total` is not increasing,
   nothing is being executed.
3. **Redis.** The queue is a Redis stream. If Redis is unreachable the API still
   accepts uploads — enqueueing happens after the response — so the backlog
   grows silently.
4. **`screening_backlog{state="UPLOADED"}`**: rising means uploads continuing,
   flat means the pile is simply not being worked.

## What to do

- Start the worker, or roll it back if it is crash-looping. **Nothing is lost**:
  a CV waiting is a row with its file already in storage, and the task is
  claimed by row status rather than by a lock (T11.2a), so restarting picks
  them up.
- If Redis lost the stream, the rows are still UPLOADED and can be re-queued;
  claiming is idempotent, so a task delivered twice screens once.

## What not to do

- **Do not re-upload the CVs.** They are already there, and a second upload of
  the same file is refused as a duplicate anyway (T14.1) — but a *different*
  export of the same CV would be screened twice and charged twice.
