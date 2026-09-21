# API design

An API is a contract other code depends on. It is cheap to get right before the
first client exists and expensive to change afterwards, so be consistent with
what the project already exposes before anything else.

## Resources and methods

- Nouns, plural, lowercase, hyphenated: `/jobs`, `/jobs/{jobId}/candidates`.
  Nest only to express ownership, and no deeper than two levels.
- `GET` reads (safe, no side effects), `POST` creates or triggers, `PUT`
  replaces, `PATCH` partially updates, `DELETE` removes. Actions that are not
  CRUD are sub-resources or explicit verbs on the resource:
  `POST /candidates/{id}/phone-screens`.
- One naming style for JSON fields across the whole API (follow the existing
  one). IDs are opaque strings to clients.
- Timestamps are ISO-8601 in UTC; money is an integer minor unit or a decimal
  string plus a currency code — never a float.

## Status codes

`200` OK · `201` created (with `Location`) · `202` accepted for async work ·
`204` no content · `400` malformed · `401` not authenticated · `403` not
allowed · `404` not found (also when the caller may not know it exists) · `409`
conflict/duplicate · `422` valid syntax, invalid semantics · `429` rate limited
(with `Retry-After`) · `5xx` server fault only.

Errors use one shape everywhere — RFC 9457 Problem Details; see
[`error-handling.md`](error-handling.md#api-error-responses).

## Requests and responses

- Validate every request against a schema; reject unknown fields on writes.
- Return explicit response DTOs, never raw database rows — internal columns
  leak otherwise, and the schema becomes the API.
- **Every list endpoint is paginated from day one**, with a default and a
  maximum page size. Prefer cursor/keyset pagination for large or fast-changing
  collections. Filtering and sorting use allow-listed fields.
- Long-running work returns `202` with a status resource to poll (or a
  webhook), not a request held open for minutes.

## Safety under retries and concurrency

- Clients and proxies **will** retry. `GET`, `PUT` and `DELETE` must be
  idempotent; make `POST` safe with an `Idempotency-Key` header or a natural
  unique key, returning the original result on replay.
- Prevent lost updates on concurrent edits with a version field or `ETag` /
  `If-Match`, returning `409`/`412` on conflict.
- Rate-limit, and cap request body size.

## Evolution

- Additive changes (new optional field, new endpoint) are safe. Removing or
  renaming a field, changing a type or meaning, or tightening validation is
  breaking.
- Clients should ignore unknown response fields; servers should not reuse a
  field name for a new meaning.
- Version when a breaking change is unavoidable (`/v1` prefix or a header —
  follow the project), and run old and new side by side through a deprecation
  window.
- Keep an OpenAPI description (generated from code where possible) in step
  with the implementation; it is the contract the frontend and tests rely on.

## Every endpoint also needs

Authentication and object-level authorization
([`security.md`](security.md#authorization)), a timeout budget, a request log
line and duration metric
([`logging-observability.md`](logging-observability.md)), and tests for its
contract ([`testing.md`](testing.md)).

## Review checklist

- [ ] Naming, casing and structure match existing endpoints
- [ ] Correct method and status codes; single error shape
- [ ] Input validated; response is an explicit DTO with no internal fields
- [ ] Lists are paginated and bounded; filters/sorts allow-listed
- [ ] Writes are idempotent or protected by an idempotency key
- [ ] Concurrent updates cannot silently overwrite each other
- [ ] Change is backward compatible, or versioned with a deprecation plan
- [ ] API description updated

## Further reading

RFC 9110 HTTP Semantics · RFC 9457 Problem Details · Stripe API reference
(idempotent requests, pagination) · Microsoft REST API Guidelines · Google API
Design Guide
