# Logging and observability

Contents: [What a good log looks like](#what-a-good-log-looks-like) ·
[Levels](#levels) · [What to log](#what-to-log) ·
[What never to log](#what-never-to-log) ·
[Correlation and tracing](#correlation-and-tracing) · [Metrics](#metrics) ·
[Health endpoints](#health-endpoints) · [Alerting](#alerting) ·
[Review checklist](#review-checklist)

The test for observability: at 3 a.m., with only logs, metrics and traces, can
someone who did not write this code tell what happened to one specific request
and why?

## What a good log looks like

- **Structured (JSON), one event per line.** Put variable data in fields, not
  in the message string, so it can be filtered and aggregated:

  ```json
  {"ts":"2026-09-21T09:14:03.120Z","level":"warn","service":"hr-api","version":"1.4.2","env":"prod","msg":"cv screening failed","event":"cv_screening.failed","traceId":"4bf92f35…","requestId":"b7c1…","jobId":"j_812","candidateId":"c_5521","provider":"screening-llm","durationMs":10003,"err":{"type":"UpstreamTimeout","message":"timeout after 10000ms"}}
  ```

- **Write to stdout/stderr, unbuffered**, and let the platform collect, ship
  and retain. The app should not manage log files, rotation or shipping — that
  breaks in containers and couples the app to infrastructure.
- **Use the project's logger**, never bare `print`/`console.log` in server code.
  Create it once with `service`, `version`, `env` bound, and derive a
  per-request child logger carrying `traceId`/`requestId`/`userId`.
- Constant, greppable `msg`; stable `event` names; consistent field names
  across services (`userId` everywhere, not `user_id` here and `uid` there).
- ISO-8601 UTC timestamps.

## Levels

| Level   | Meaning                                                                             | Example                                                  |
| ------- | ----------------------------------------------------------------------------------- | -------------------------------------------------------- |
| `error` | Something failed that a human needs to look at. Should be rare enough to alert on.  | unhandled exception, data integrity violation            |
| `warn`  | Degraded but handled. Worth a look if it trends up.                                 | retry succeeded, fallback used, upstream 5xx, rate limit |
| `info`  | Significant lifecycle and business events.                                          | service started, job created, CV batch queued, login     |
| `debug` | Developer detail. **Off in production by default**; make the level configurable at runtime rather than leaving it on "just in case". | payload shapes, branch decisions |

An expected client mistake (validation failure, 404, wrong password) is `info`
or `warn`, not `error` — otherwise error-rate alerts become noise and get
ignored.

## What to log

- Request completion at the edge: method, route template (not the raw URL with
  IDs and query strings), status, duration, `traceId`, authenticated principal.
  One line per request, via middleware — not hand-written in each handler.
- Every outbound call to another system: target, operation, duration, outcome.
- State changes that matter to the business, with the IDs needed to find them.
- Security-relevant events: login success/failure, permission denied, password
  or role changes, token issue/revoke, admin actions, export of personal data.
- Background jobs: start, finish, duration, items processed, failures.
- Errors **once**, at the layer that handles them, with the full cause chain
  and stack. Do not also log them at each layer on the way up.

Skip: entering/exiting functions, values that are already in the trace, logs
inside tight loops, and "here" debugging left behind.

## What never to log

Logs are copied to more systems, kept longer and read by more people than the
database. Treat them as a leak surface.

- Passwords, API keys, tokens, session IDs, cookies, `Authorization` headers,
  connection strings, private keys.
- Payment card data, bank details, government IDs.
- Personal data beyond a pseudonymous ID: names, emails, phone numbers,
  addresses, date of birth, CV/resume contents, call transcripts, salary
  details, health or other special-category data. Log `candidateId`, not the
  candidate.
- Whole request/response bodies or whole objects "for convenience" — this is
  how the above end up in logs by accident. Log an allow-list of fields.

Configure redaction in the logger (by field name) as a safety net, and do not
rely on it. Neutralize untrusted input before logging it (strip CR/LF, or let
the JSON encoder escape it) so attackers cannot forge log lines.

## Correlation and tracing

- Accept or create a trace/request ID at the edge, put it on every log line,
  return it in the response (header and error body), and pass it on every
  outbound call and queue message.
- Prefer the **W3C Trace Context** header (`traceparent`) via **OpenTelemetry**
  over a home-grown `X-Correlation-Id`: it gives real parent/child spans across
  services, not just a shared string. Keeping a legacy header alongside is
  fine.
- Use OpenTelemetry auto-instrumentation for HTTP, database and queue clients
  before adding manual spans. Add manual spans around significant units of work
  only.
- Inject `traceId`/`spanId` into logs so logs and traces join.

## Metrics

Logs explain one request; metrics show the system. For every service and every
dependency it calls, capture **RED**: Rate, Errors, Duration (as a histogram —
report p50/p95/p99, never just the average). For every resource (CPU, memory,
connection pool, queue, disk), capture **USE**: Utilization, Saturation,
Errors. Together these cover Google SRE's four golden signals.

Add a few business metrics that tell you whether the product works (CVs
screened per hour, screening failure rate, call completion rate).

Keep label cardinality bounded: route templates and status classes are fine;
user IDs, request IDs and raw URLs are not — they explode the metrics store.

## Health endpoints

- **Liveness** — "is this process stuck?" Cheap, no dependency checks. Failing
  it gets the container restarted, so checking the database here turns a
  database blip into a restart storm.
- **Readiness** — "can I take traffic right now?" May check critical
  dependencies. Fail it during startup and as the first step of graceful
  shutdown.
- **Startup** probe for slow-booting services so liveness does not kill them
  mid-boot.

Health endpoints expose no sensitive detail and are excluded from request logs
and from auth.

## Alerting

Alert on **symptoms users feel** — error rate, latency, failed jobs, queue age
— against an SLO, not on causes such as CPU. Every page must be urgent and
actionable and link to a runbook; everything else belongs on a dashboard.

## Review checklist

- [ ] Project logger used; structured fields, not string concatenation
- [ ] Level matches severity; expected client errors are not `error`
- [ ] Trace/request ID present and propagated to outbound calls
- [ ] No secrets, tokens or personal data; no whole-object/body dumps
- [ ] Error logged once with its cause; not at every layer
- [ ] New outbound calls and jobs emit duration and outcome
- [ ] No high-cardinality metric labels
- [ ] New service or worker has liveness and readiness endpoints

## Further reading

OWASP Logging Cheat Sheet · The Twelve-Factor App, XI. Logs · Google SRE Book,
"Monitoring Distributed Systems" · OpenTelemetry docs (observability primer,
context propagation) · Grafana Labs, "The RED Method" · Kubernetes docs,
liveness/readiness/startup probes
