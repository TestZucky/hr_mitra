# Exception and error handling

Contents: [Two kinds of error](#two-kinds-of-error) ·
[Where to catch](#where-to-catch) · [Boundaries](#validate-at-the-boundary) ·
[API error responses](#api-error-responses) ·
[Calling other systems](#calling-other-systems) ·
[Cleanup and shutdown](#cleanup-and-shutdown) · [Frontend](#frontend) ·
[Review checklist](#review-checklist)

## Two kinds of error

Treat these differently — mixing them up is the root of most bad error code.

| Kind                        | Examples                                                                          | What to do                                                                                                                                   |
| --------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| **Operational** (expected)  | invalid input, not found, conflict, permission denied, timeout, dependency down   | Model it explicitly (typed error / result), handle it, return a meaningful response. Usually `WARN` or `INFO`, not `ERROR`.                  |
| **Programmer error** (bug)  | null dereference, broken invariant, impossible state, wrong argument type         | Do not "handle" it. Let it propagate to the top-level handler, log with full detail, return a generic 500, and fix the code.                 |

Define a small set of application error types (for example `ValidationError`,
`NotFoundError`, `ConflictError`, `ForbiddenError`, `UpstreamError`) carrying a
stable machine-readable `code`. Callers branch on the type or code, never on
message text — messages get reworded, codes are a contract.

## Where to catch

Catch an error only where you can add value:

- **recover** — fall back, retry, use a default
- **translate** — turn a low-level error into a domain error, or a domain error
  into an HTTP response
- **add context** — wrap with what you were doing, preserving the original
  cause (`new Error(msg, { cause })` in JS/TS, `raise X from e` in Python,
  `fmt.Errorf("…: %w", err)` in Go, cause chaining in Java/Kotlin)
- **clean up** — release a resource, then rethrow

If none of those apply, let it propagate. Avoid:

- **Swallowing**: empty `catch`, `catch → return null`, `except: pass`. The
  failure still happened; now nobody knows.
- **Log-and-rethrow at every layer**: one failure becomes five log entries and
  error counts become meaningless. Log once, where the error is finally
  handled (normally the top-level handler).
- **Catch-all around large blocks**: it catches bugs you did not anticipate and
  treats them as the failure you did.
- **Exceptions for normal control flow**, or returning `null`/`-1`/`false` to
  mean "something went wrong" with no reason attached.
- **Losing the cause**: `throw new Error("failed")` inside a catch discards the
  stack that would have explained it.

Install one **top-level handler** per entry point (HTTP middleware, queue
consumer wrapper, job runner, process-level `unhandledRejection` /
`uncaughtException`). It logs full detail server-side, maps known error types
to responses, and turns everything else into a generic 500. After a truly
unexpected process-level error, exit and let the orchestrator restart the
process — state may be corrupt.

## Validate at the boundary

Every place untrusted data enters — HTTP request, queue message, file, webhook,
third-party response, environment variables — validate it against a schema
immediately and reject with a clear error. Inside the boundary, code can then
assume well-typed data and stay simple.

Validate configuration at startup and refuse to boot if something required is
missing or malformed. Crashing at deploy time is far cheaper than failing on
the first request that needs the missing value at 3 a.m.

## API error responses

Use one error shape across the whole API. Prefer **RFC 9457 Problem Details**
(`application/problem+json`; it obsoletes RFC 7807, which older articles still
cite):

```json
{
  "type": "https://api.example.com/problems/validation-error",
  "title": "Request validation failed",
  "status": 422,
  "detail": "salaryMax must be greater than or equal to salaryMin",
  "instance": "/jobs",
  "code": "VALIDATION_ERROR",
  "errors": [{ "field": "salaryMax", "message": "must be >= salaryMin" }],
  "traceId": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

- Correct status codes: 400 malformed, 401 unauthenticated, 403 forbidden,
  404 not found, 409 conflict, 422 semantically invalid, 429 rate limited,
  5xx only for server-side failures. Never return 200 with an error body.
- **Never leak internals**: no stack traces, SQL, file paths, hostnames,
  library versions or raw upstream error bodies. They help attackers and
  confuse users. Full detail goes to the server log; the response carries a
  `traceId` so support can join the two.
- Do not reveal whether an account exists through differing auth errors.

## Calling other systems

Everything across a network will eventually be slow or down.

- **Timeout on every call** — database, cache, HTTP, queue. Library defaults
  are often "no timeout", and one hung dependency can then exhaust every
  thread or connection in the service.
- **Retry only what is safe and likely to succeed**: transient failures
  (timeouts, 429, 502/503/504, connection reset) on idempotent operations. Use
  exponential backoff **with jitter** and a small cap (2–3 attempts) —
  synchronized fixed-delay retries turn a blip into an outage. Never retry
  validation or auth failures.
- **Make writes idempotent** before retrying them: accept an idempotency key or
  use a natural unique key, so a retry cannot double-charge or double-create.
- **Retry at one layer only.** Retries at three layers multiply (3×3×3 = 27
  calls).
- **Circuit breaker** around dependencies that fail for sustained periods: fail
  fast, give the dependency room to recover, probe with a half-open state. Use
  the project's resilience library rather than hand-rolling one.
- **Degrade deliberately**: decide per dependency whether its failure should
  fail the request, serve a fallback, or skip an optional feature.
- Propagate deadlines/cancellation so work stops when the caller has gone.

## Cleanup and shutdown

- Release connections, file handles, locks and transactions on **every** exit
  path: `finally`, `using`/`with`, `defer`, try-with-resources.
- Keep transactions short and never hold one open across a network call.
- **Graceful shutdown** on `SIGTERM`: start failing the readiness check, stop
  accepting new work, finish in-flight requests within a deadline, close pools,
  exit 0. Without it every deploy drops requests.

## Frontend

- Put **error boundaries** around independent regions (route, panel, widget),
  each with a fallback and a way to retry — one broken widget should not blank
  the page. Boundaries do not catch errors in event handlers or async code;
  those need explicit handling that sets error state.
- Every async view has four states: loading, empty, error, success. Design the
  error state; do not leave a spinner forever.
- Show users what happened and what they can do, in plain language. Never show
  raw exception text or an upstream payload.
- Handle 401 (re-authenticate) and 403 centrally in the API client, not per
  call site.
- Report unexpected client errors to the error-tracking service, without
  personal data.

## Review checklist

- [ ] No swallowed errors, empty catches, or catch-all around broad blocks
- [ ] Errors wrapped with context and the original cause preserved
- [ ] Logged once, at the handling layer
- [ ] Input validated at the boundary; config validated at startup
- [ ] Correct status codes; single error shape; nothing internal leaked
- [ ] Every outbound call has a timeout; retries are bounded, jittered and only
      on idempotent operations
- [ ] Resources and transactions released on failure paths
- [ ] UI has a real error state and a recovery action

## Further reading

OWASP Error Handling Cheat Sheet · RFC 9457 Problem Details for HTTP APIs ·
AWS Architecture Blog, "Exponential Backoff and Jitter" · Azure Architecture
Center, Retry and Circuit Breaker patterns · Stripe, "Designing robust and
predictable APIs with idempotency" · Kubernetes docs, Pod lifecycle and
termination · React docs, error boundaries
