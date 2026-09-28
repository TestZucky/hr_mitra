# HighErrorRate

**More than 5% of requests have been failing for ten minutes.**

## What it means

The API accepted requests and then failed at them. This is 5xx only — a 4xx is
the API telling a client no, which is it working.

## What to look at

1. **Which route.** `sum by (route, status) (rate(http_requests_total{status=~"5.."}[5m]))`.
   One route failing is a bug in that endpoint; everything failing is a
   dependency.
2. **The error tracker.** A 5xx raises an unhandled error, so there is a report
   with a stack trace and a release on it (T28.2). If the reports started at a
   deploy, that is the answer.
3. **`/health/ready`.** It checks the database and Redis. Ready but failing
   means the dependency is up and something else is wrong.

## What to do

- If it started with a deploy: **roll back to the previous revision**. The
  images are tagged with the commit (T27.1), so the previous one is still there.
- If the database is refusing connections: check the connection count. Both
  processes have small pools on purpose, and PostgreSQL counts them together.
- If one route is failing: the trace id on the report ties it to the request's
  own log line, which has the route, the status and nothing about the person.

## What not to do

- **Do not restart everything to see if it helps.** The error tracker's grouping
  and the metrics' history are how this gets diagnosed, and a restart loses the
  in-flight work without clearing the cause.
