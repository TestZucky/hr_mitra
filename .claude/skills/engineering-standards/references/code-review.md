# Code review

Contents: [The standard](#the-standard) · [What to look for](#what-to-look-for-in-order)
· [Scope and size](#scope-and-size) · [What not to comment on](#what-not-to-comment-on)
· [Writing comments](#writing-comments) · [Severity labels](#severity-labels)

The `review-mr` skill turns this into a step-by-step workflow; this file is the
reference for the judgment calls.

## The standard

**Approve a change once it clearly improves the overall health of the codebase,
even if it is not perfect.** There is no perfect change, only better ones.
Blocking on preference slows the team for no gain; waving through a change that
makes the system worse is the other failure. A reviewer's job is to find what
would hurt users, data or future maintainers — not to make the code look the
way they would have written it.

Technical facts and the project's documented conventions outrank opinion. Where
it is purely taste, the author's choice stands.

## What to look for, in order

Spend effort where mistakes are most expensive. Style is last because it is
cheap and mostly automatable.

1. **Intent** — read the description and ticket first. Does the change solve
   that problem? Is it the right problem? Does the description match what the
   diff really does?
2. **Correctness** — logic errors, off-by-one, null/empty handling, wrong
   conditions, concurrency and ordering, time zones, error paths, partial
   failure, behaviour on retry or duplicate request.
3. **Data safety** — migrations, destructive queries, backfills, transaction
   boundaries ([`database-changes.md`](database-changes.md)). Give this
   disproportionate attention: it is the hardest thing to undo.
4. **Security** — authentication *and* object-level authorization on new
   endpoints, input validation, injection, secrets, personal data exposure,
   new dependencies ([`security.md`](security.md)).
5. **Design and complexity** — does it fit the architecture? Is it more
   complex than the problem needs? Flag speculative generality: abstractions,
   options and extension points for needs that do not exist.
6. **Failure and operability** — timeouts, retries, error handling
   ([`error-handling.md`](error-handling.md)); can this be diagnosed from its
   logs and metrics ([`logging-observability.md`](logging-observability.md))?
   Backward compatibility of APIs and config. Rollback story.
7. **Tests** — do they exercise the changed behaviour, and would they fail
   without the change? Equally, flag low-value tests: implementation-detail
   assertions, over-mocking, snapshot dumps, coverage padding
   ([`testing.md`](testing.md)).
8. **Performance** — only where it plausibly matters: N+1 queries, unbounded
   lists, work inside loops, missing indexes, large payloads, blocking calls on
   hot paths.
9. **Readability** — names, structure, comments that explain *why*. Could the
   next person change this safely?
10. **Config, infra, dependencies** — new dependency justified (maintenance,
    licence, size, install scripts)? Lockfile diff contains only what is
    expected? Config documented and safe by default? Dockerfile/CI changes
    follow [`containerization.md`](containerization.md)?

Read the surrounding code, not just the diff hunks — many bugs live in what the
change *did not* update (another caller, a second code path, the docs, a cache
key, a serializer).

## Scope and size

- One change, one purpose. A reviewer can hold roughly 200–400 changed lines in
  their head; beyond that review quality collapses. It is legitimate to ask
  for a large change to be split.
- **Refactors and behaviour changes travel separately.** Mixed together, the
  behaviour change hides inside the noise and a revert takes the refactor with
  it.
- Flag unrelated drive-by edits (reformatting, renames, dependency bumps,
  "while I was here" cleanups) and ask for them to move to their own change.
- Flag gold-plating too: features, options and abstractions nobody asked for.

## What not to comment on

- Anything a formatter or linter enforces or could enforce. If it matters, add
  the rule; do not spend human review on it.
- Pure personal preference with no effect on correctness, clarity or
  consistency with the codebase.
- Pre-existing problems in code the change did not touch — mention once as a
  non-blocking note at most.
- Hypothetical future requirements.

## Writing comments

- Comment on the code, not the person. Ask when unsure rather than assert:
  "What happens if `items` is empty here?"
- Say **what** is wrong, **why** it matters, and **what would fix it** — with a
  concrete suggestion or snippet where that is quick.
- State severity on every comment so the author never has to guess what blocks
  the merge.
- Group repeated instances: comment once and say "same in X and Y".
- Say what is good when it is genuinely good — it reinforces the patterns you
  want repeated.
- Be timely: a good review within a working day beats a perfect one next week.

## Severity labels

Conventional-Comments style: `label (decoration): subject`, then the
explanation.

| Label        | Meaning                                                        | Blocks merge?              |
| ------------ | -------------------------------------------------------------- | -------------------------- |
| `issue`      | A real problem: bug, data risk, security hole, broken contract | Yes (unless `non-blocking`) |
| `question`   | Reviewer cannot judge without an answer                        | Until answered             |
| `suggestion` | A concrete improvement with reasoning                          | State which                |
| `chore`      | Required mechanical step (update changelog, regenerate client) | Yes                        |
| `nitpick`    | Trivial, optional polish                                       | No                         |
| `thought`    | Idea or FYI for the future                                     | No                         |
| `praise`     | Something done well                                            | No                         |

Example:

> **issue (blocking):** `GET /candidates/{id}` checks that the user is logged
> in but not that the candidate belongs to their company, so any user can read
> any candidate by changing the ID. Scope the lookup by `companyId` (as
> `getJob` does) and return 404 when it does not match.

## Further reading

Google Engineering Practices (The Standard of Code Review; What to look for in
a code review; Small CLs) · Conventional Comments · GitLab code review
guidelines · GitHub Blog, "How to review code effectively" · OWASP Top 10 (2025)
