# WorkerTasksFailing

**More than one queued task in ten has failed for ten minutes.**

## What it means

The worker is running and trying. Something it depends on is not: the database,
the object store, or the CVs themselves.

Unlike a stale backlog, this is *visible* to an HR — a CV that fails every
attempt ends as FAILED with a reason on the row (T15.2).

## What to look at

1. **`sum by (task) (rate(worker_tasks_total{outcome="failed"}[10m]))`** — which
   task. `screen_application` and `extract_requirements` fail for different
   reasons.
2. **The error tracker** for the stack trace and the release.
3. **The failure reasons on the rows themselves**: a burst of "we could not read
   any text from this CV" is somebody uploading scans, which is not an incident.

## What to do

- If the reason is the object store: check the bucket's credentials and that the
  service account can still read. A rolled key looks exactly like this.
- If it is the database: connection limits, as in `high-error-rate.md`.
- **If the CVs are simply unreadable, close the alert.** The product is
  behaving correctly and the HR is being told. This is the case worth
  recognising before changing anything.

## What not to do

- **Do not raise the retry count to make the graph look better.** Retrying a CV
  that cannot be read costs a model call each time and ends in the same place.
