---
name: review-mr
description: Review a merge request, pull request, branch or diff against the team's engineering standards and report prioritized, verified findings with severity labels and a clear verdict. Use this whenever the user asks to review, check, audit or give feedback on an MR, PR, branch, commit range or "my changes" ("review MR 42", "review this PR", "can you look at my branch before I raise it", "is this ready to merge", a pasted GitHub or GitLab link) — including reviewing the assistant's own work before it is committed. Covers correctness, database/migration safety, security, scope creep, error handling, logging, test value and container/CI changes.
argument-hint: "[MR/PR number, URL or branch — defaults to the current branch]"
---

# Review a merge request

A useful review finds the few things that would hurt users, data or the next
maintainer, explains them clearly enough to act on, and says plainly whether
the change can merge. It does not list everything that could be different.

The approval standard: **approve when the change clearly improves the overall
health of the codebase, even if it is not perfect.** Detailed guidance on
judgment calls lives in
[`../engineering-standards/references/code-review.md`](../engineering-standards/references/code-review.md)
(from the repo root: `.claude/skills/engineering-standards/references/`). Read
it at the start of the first review in a session.

This is a read-only activity. Do not modify code, push, or post comments to the
MR unless the user asks.

## 1. Get the change

Work out the target from the argument, otherwise the current branch:

| Target                  | Commands                                                                                                                   |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| GitHub PR number or URL | `gh pr view <n> --json title,body,author,baseRefName,headRefName,files,additions,deletions` · `gh pr diff <n>` · `gh pr checks <n>` |
| GitLab MR number or URL | `glab mr view <n>` · `glab mr diff <n>`                                                                                    |
| Local branch            | `base=$(git merge-base origin/<default> HEAD)` · `git log --oneline $base..HEAD` · `git diff $base...HEAD`                  |
| Uncommitted work        | `git status` · `git diff` · `git diff --staged`                                                                            |

Detect the platform from `git remote -v`. For a remote MR, check out the branch
(or fetch it) when you need to read surrounding code or run anything — a diff
alone hides the context most bugs live in.

## 2. Understand the intent first

Read the title, description, linked ticket and commit messages. Write down in a
sentence what the change is *supposed* to do. Everything else is judged against
that:

- Does the diff do what the description says — all of it, and only it?
- Is the description missing or misleading? That is itself a finding.
- Are CI checks passing? A red pipeline goes at the top of the report.

## 3. Triage by risk

Skim the file list and size, then order your attention by blast radius:

1. database migrations, schema, raw SQL, data scripts
2. authentication, authorization, payments, personal data
3. public API contracts and shared libraries
4. infrastructure: Dockerfile, CI, deploy config, dependencies and lockfiles
5. core business logic
6. UI, tests, docs

The team's limit is **500 changed lines per merge request** (additions +
deletions, not counting lockfiles and generated files). Check it with
`git diff --shortstat`; a request over the limit is a finding in its own right,
with a proposed split into independently mergeable slices.

If the change is too large or mixes unrelated concerns, say so up front and
recommend how to split it; then review what you can, most-risky parts first.

**If it touches the database at all, follow the `review-db-change` skill for
those files** and fold its findings into this report. Schema mistakes are the
ones that cannot be reverted.

## 4. Review

Go through the change in the priority order from `code-review.md`: intent →
correctness → data safety → security → design and complexity → failure handling
and operability → tests → performance → readability → config/infra/dependencies.
Load the matching reference from `.claude/skills/engineering-standards/references/`
when an area needs depth (`backend-layering.md`, `error-handling.md`,
`logging-observability.md`, `security.md`, `testing.md`, `containerization.md`,
`api-design.md`).

Things this team cares about in particular:

- **Layering.** Backend code goes routes → resource → service → repository →
  model, each feature in its own folder. A query in a route handler, an ORM
  object on its way to a client, a status code below the resource layer, or a
  file dropped in a shared `services/` directory are all findings — see
  `backend-layering.md` for the checklist.
- **Scope discipline.** Flag anything beyond the stated task: unrelated
  refactors, renames, reformatting, dependency bumps, speculative abstractions,
  options nobody asked for. Ask for them to move to a separate change.
- **Test value, both directions.** Missing tests for risky behaviour is a
  finding. So are tests that add no protection: testing trivial code or the
  framework, asserting implementation details, mocking everything, snapshot
  dumps, coverage padding. Ask for those to be removed, not just tolerated.
- **Failure paths.** Bad input, empty results, dependency timeouts, duplicate
  and concurrent requests, partial failure in multi-step writes.
- **What the diff did not change** but should have: other callers, a second
  code path, serializers, cache keys, API docs, `.env.example`, migrations for
  a model change.

Do not comment on formatting or anything a linter decides, on personal
preference, or on pre-existing problems in untouched code (one non-blocking
note at most).

## 5. Verify before you report

A false finding costs the author more time than a missed nit and erodes trust
in every other comment. For each candidate finding:

- Open the surrounding code and confirm the problem is real — the null case is
  reachable, the caller really does pass that value, the check is not already
  done upstream.
- Where cheap, prove it: run the tests, typecheck, or a small reproduction.
- If you cannot confirm it, phrase it as a `question`, not an `issue`.
- Drop anything you would not defend if the author pushed back.

## 6. Report

Use this structure. Omit a section when it would be empty rather than writing
"none". Every finding has a location, a severity label, the reason it matters
and a concrete fix.

```markdown
## Review: <title> (<MR/PR ref or branch>)

**Verdict:** Approve | Approve with nits | Request changes — <one-line reason>

**Intent check:** <what it is meant to do; whether the diff does that, fully and only>

### Blocking
1. **issue (blocking):** `path/to/file.ts:42` — <what is wrong>.
   Why it matters: <impact>. Fix: <concrete suggestion>.

### Non-blocking
- **suggestion:** `path:line` — …
- **nitpick:** `path:line` — …

### Database changes
<verdict and findings from review-db-change, if any schema/data change>

### Tests
<what is covered, what is not and whether that gap is acceptable; low-value tests to remove>

### Scope
<anything that should be split out or dropped>

### Done well
<one or two specific things, only if genuine>
```

Severity labels: `issue` (a real problem), `question` (cannot judge without an
answer), `suggestion`, `chore` (required mechanical step), `nitpick`, `thought`,
`praise`. Mark `issue`/`suggestion` as `(blocking)` or `(non-blocking)`.

Keep the list short and ranked. Ten findings where two matter is a worse review
than the two alone. If the user then asks you to fix the findings, switch to
making the smallest change that resolves each one.
