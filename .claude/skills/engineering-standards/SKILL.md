---
name: engineering-standards
description: The team's standards for writing production-grade application code, scope discipline (smallest change, no speculative work), backend layering (routes → resource → service → repository → model, one folder per feature), exception/error handling, logging and observability, configuration and secrets, security, API design, pragmatic testing, database changes, containerization and deployment readiness. Consult this whenever writing, changing or reviewing backend, frontend, infrastructure or database code that is meant to ship, adding an endpoint, a service, a migration, a Dockerfile, a background job, error handling or logging, and whenever the user asks for "production ready", "production grade", "best practices", "do it properly", hardening, or asks how something should be done. The implement-task, fix-bug, review-mr and review-db-change skills build on it.
---

# Engineering standards

These are defaults for building software that survives production: it fails
loudly and safely, can be debugged from its logs, can be deployed and rolled
back without drama, and can be changed by the next person without fear.

Two rules sit above everything else:

1. **The repository's existing conventions win.** If this project already has a
   way of doing errors, logging, tests or layout, follow it. Use these
   standards to fill gaps and to judge new code, not to rewrite working code.
2. **Apply standards in proportion to the change.** A new public endpoint
   deserves validation, error mapping, logs and a test. A label change deserves
   none of that. Gold-plating is a defect too.

## Core principles

### Do the minimal task needed

Build what was asked, fully, and stop. Every extra line is something to review,
test, secure and maintain, and speculative code is usually wrong about the
future it was written for.

- Solve today's requirement. Add the abstraction when the second real use case
  arrives, not before (YAGNI).
- Do not refactor, rename, reformat or upgrade things the task does not need.
  Note them as follow-ups. Behaviour changes and refactors go in separate
  changes so each can be reviewed and reverted on its own.
- Prefer the standard library and existing dependencies over a new dependency.
  Each dependency is a supply-chain and upgrade liability.
- Prefer boring, widely understood solutions over clever ones.
- Delete dead code rather than commenting it out; version control remembers.

### Make failure explicit

Errors are part of the design, not an afterthought. Validate at the edges, fail
fast, never swallow an error silently, and never show internals to a client.
→ [`references/error-handling.md`](references/error-handling.md)

### Make the system observable

If it is not logged, measured or traced, it did not happen as far as the
on-call engineer is concerned. Structured logs, a request/correlation ID on
everything, no secrets or personal data in logs.
→ [`references/logging-observability.md`](references/logging-observability.md)

### Treat the database as the hardest thing to change

Code rolls back in seconds; data does not. Every schema change must be safe
while the previous app version is still running, must not lock hot tables, and
must have a way back.
→ [`references/database-changes.md`](references/database-changes.md)

### Test behaviour that matters, not lines

Write the tests that would catch a real regression in business rules and public
contracts. Skip tests of the framework, trivial code and implementation
details. Coverage percentage is not a goal.
→ [`references/testing.md`](references/testing.md)

### Secure by default

Never trust input, never hardcode or log secrets, check authorization on every
object access, use parameterized queries, keep dependencies patched.
→ [`references/security.md`](references/security.md)

### Build once, configure per environment, run anywhere

Small, non-root, reproducible images; configuration and secrets from the
environment; health endpoints; graceful shutdown.
→ [`references/containerization.md`](references/containerization.md)

### Put backend code in the same place every time

Every backend change follows one path, routes → resource → service →
repository → model, and every feature owns all five of its files in its own
folder. The ORM stops at the repository; HTTP stops at the resource.
→ [`references/backend-layering.md`](references/backend-layering.md)

### Design APIs as contracts

Consistent resource naming, correct status codes, one error shape, pagination
on every list, idempotency for retried writes, backward-compatible evolution.
→ [`references/api-design.md`](references/api-design.md)

### Draw diagrams in Mermaid

Any diagram in a Markdown doc or README is a fenced `mermaid` block, never
ASCII art. GitHub renders it, and it stays editable as text.

### Never write an em dash

No `—` anywhere we write: UI copy, error and email text, prompts we add,
comments, docstrings, logs, docs, commit messages and PR descriptions. Use a
comma, a colon, a full stop or parentheses instead. An empty value in the UI
is `-`, not `—`. The product owner asked for this on 2026-09-27; check with
`git grep -n "—"` before shipping. Two exceptions: a versioned prompt file
already in use (`<name>.vN.md`) is never edited in place, and test data that
quotes a real document keeps its text.

### Confirmation pop-ups are short and all the same shape

Every "are you sure?" uses `ConfirmDialog` (`frontend/src/components/ui/`)
with a question for a title, at most one short `lead` line, then two to four
`points`, each an icon and a few words. No paragraphs: the product owner
found them hard to read (2026-10-02). A link or extra note goes in
`children`, under the points. The confirming button is a verb, never "OK".

## Which reference to read

Read only what the change touches, they are independent.

| The change involves…                                            | Read                                                                        |
| --------------------------------------------------------------- | --------------------------------------------------------------------------- |
| any new or moved backend file, where the code goes             | [`backend-layering.md`](references/backend-layering.md)                     |
| try/catch, error types, API error responses, retries, timeouts  | [`error-handling.md`](references/error-handling.md)                         |
| log statements, request IDs, metrics, tracing, health endpoints | [`logging-observability.md`](references/logging-observability.md)           |
| migrations, schema, indexes, queries, transactions, backfills   | [`database-changes.md`](references/database-changes.md)                     |
| deciding whether/what to test                                   | [`testing.md`](references/testing.md)                                       |
| auth, input handling, secrets, file upload, dependencies        | [`security.md`](references/security.md)                                     |
| Dockerfile, compose, CI image build, runtime config, deployment | [`containerization.md`](references/containerization.md)                     |
| new or changed HTTP endpoints                                   | [`api-design.md`](references/api-design.md)                                 |
| reviewing someone's change                                      | [`code-review.md`](references/code-review.md) (or use the `review-mr` skill) |

## Definition of done

A change is ready to merge when:

- It does what was asked, and nothing that was not.
- Format, lint, typecheck, tests and build pass, and the change was exercised
  for real, not just compiled.
- Failure paths were considered: bad input, missing data, dependency down,
  duplicate or concurrent request.
- New behaviour can be diagnosed from logs without attaching a debugger.
- No secrets, credentials, personal data or debug output were added to code,
  logs, images or commits.
- Schema changes are backward compatible with the currently deployed app and
  have a rollback path.
- New configuration is documented where the project documents config (for
  example `.env.example`) and has a safe default or fails fast at startup.
- Any diagram in the docs is Mermaid.
- No em dash (`—`) was added anywhere.
- Any new confirmation uses `ConfirmDialog` with a lead and icon points.
- The diff contains only this change.
