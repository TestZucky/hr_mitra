---
name: implement-task
description: Implement a feature, ticket, user story or change request end to end with the smallest correct change — understand, explore existing patterns, plan (splitting anything over 500 changed lines into sub-tasks), implement on a task branch, verify, self-review, ship (commit, push, open the merge request), report. Use this whenever the user asks to implement, build, add, create, wire up, change or extend functionality ("implement this task", "add an endpoint for…", "build the X page", "pick up ticket ABC-123", "make it do Y"), even if they never say the word "task". Not for pure bug fixes (use fix-bug) or for reviewing someone else's change (use review-mr).
argument-hint: "[task description, ticket ID or link]"
---

# Implement a task

The goal is a change a careful senior engineer would be happy to merge: it does
what was asked, nothing else, fits the codebase it lands in, and has been shown
to work. Most bad changes fail on "nothing else" — extra abstractions, drive-by
refactors and padding tests make a change harder to review and riskier to ship
than the feature itself.

## 1. Understand what is being asked

- Restate the task in one or two sentences, plus the acceptance criteria: what
  will be observably true when this is done?
- Note what is explicitly **out of scope**. If the ticket says "add the
  endpoint", the admin UI for it is out of scope.
- If a ticket ID or link was given, read it (and its comments) before anything
  else — the real requirement is often in the discussion, not the title.
- Ask a question only when the answer changes what you build and you cannot
  find it in the ticket, the code, or sensible convention. Otherwise choose the
  conventional option, say so in the final report, and keep moving.

## 2. Explore before writing

New code should look like it was always there. Before designing anything:

- Read the project's `CLAUDE.md` / `README` / contributing notes.
- Find the closest existing feature and trace it end to end (route → handler →
  service → data access → tests). That is the template to follow.
- Search for helpers you would otherwise rewrite: validation, error types,
  logger, HTTP client, date/money formatting, UI primitives.
- Check how errors, logging, config and tests are done *in this repo*. Repo
  convention beats general preference.

## 3. Plan the smallest change that fully solves it

Write a short plan (a few bullets, in your reply — not a file) covering: files
to touch, new files and why each must exist, data model changes, and how you
will verify it.

Scope guardrails — do not do these unless the task requires them or the user
asked:

- Refactor, rename, reformat or "tidy" code you are not otherwise changing.
- Add abstraction for a second use case that does not exist yet (interfaces
  with one implementation, generic base classes, plugin points, config flags
  for behaviour nobody asked to vary).
- Upgrade dependencies, or add a new one when the standard library or an
  existing dependency does the job.
- Add comments, docstrings or type annotations to untouched code.
- Create new docs, READMEs or scripts.

When you notice something worth fixing outside the task, **write it down for
the final report instead of fixing it.** A separate, focused change is easier
to review, revert and bisect. The exception: if the existing structure makes
the task unreasonably hard or unsafe, propose "refactor first, then implement"
as two steps and do the refactor as its own change.

If the plan touches the database, read
[`../engineering-standards/references/database-changes.md`](../engineering-standards/references/database-changes.md)
before writing the migration — schema mistakes are the most expensive kind to
undo.

### Keep every merge request under 500 changed lines

A merge request is reviewed by a person in one sitting, so its size is a hard
limit, not a preference: **at most 500 changed lines (additions + deletions)
per merge request.** Lockfiles and generated files (`package-lock.json`,
`uv.lock`, build output, generated clients) do not count; migrations, tests,
config and docs do.

- **Estimate before writing code.** If the task has sub-tasks in the
  implementation plan (`T08.1`, `T08.2`, …), implement exactly one sub-task per
  merge request. If it has none and will not fit in 500 lines, split it into
  sub-tasks first, add them to the plan under the task, and tell the user the
  split before starting.
- **A good sub-task is a vertical slice that leaves the default branch
  working**: it builds, passes checks and can be merged and deployed on its
  own, even if the feature is not yet complete or visible. Typical cuts:
  migration and models → service and endpoint → frontend wiring; one endpoint
  per request; backend before frontend. Do not split by file type in a way that
  leaves half a change that cannot run, and never split a fix from the test
  that proves it.
- **Measure before shipping**: `git diff --shortstat <default>...HEAD` (exclude
  lockfiles and generated files with pathspecs such as
  `':!**/package-lock.json'`). If the branch is over the limit, do not open an
  oversized request and do not trim quality to fit (dropping validation, error
  handling or a needed test is not a way to save lines) — split the branch into
  two sub-tasks instead.
- **Order of sub-tasks**: start the next sub-task from the updated default
  branch once the previous request is merged. If the user asks to continue
  before it is merged, branch off the previous sub-task's branch, open the new
  request against that branch, and say in its description that it is stacked.

## 4. Implement

- **Work on a task branch, never on the default branch.** Before the first
  edit, update the default branch and branch off it: `<task-id>-<short-slug>`
  when there is a task or ticket ID (`t01-responsive-frontend`,
  `t08-1-create-job-endpoint` for sub-task T08.1), otherwise a short kebab-case
  slug. One sub-task, one branch, one merge request. If you are already on a
  branch for this task, continue there. Uncommitted changes that are not yours
  stay untouched and unstaged.
- Match the surrounding code: naming, file layout, error style, comment
  density, import order.
- **Backend code goes routes → resource → service → repository → model, one
  folder per feature.** Read
  [`../engineering-standards/references/backend-layering.md`](../engineering-standards/references/backend-layering.md)
  before adding or moving a backend file.
- Apply the engineering standards **to the code you are writing**, at the depth
  that code deserves. A new endpoint needs input validation, proper error
  mapping and useful logs; a copy change needs none of that. When the task
  touches one of these areas, read the matching file in
  `.claude/skills/engineering-standards/references/` (path from the repo root):
  `error-handling.md`, `logging-observability.md`, `security.md`,
  `api-design.md`, `containerization.md`, `database-changes.md`.
- Validate at the boundary, keep the core simple, and let unexpected errors
  propagate to the central handler rather than catching them "just in case".
- No leftovers: no commented-out code, debug prints, TODOs without an owner, or
  unused parameters kept "for later".

## 5. Tests — only the ones that earn their keep

Add or update a test when it protects behaviour someone would be upset to see
break:

- business rules and non-trivial logic (calculations, state transitions,
  permission checks, parsing)
- the contract of a public boundary (API endpoint, exported function, component
  behaviour a user sees)
- edge cases that carry real risk (empty, boundary values, invalid input,
  failure of a dependency)

Do not write tests that only restate the implementation or the framework:
getters/setters, constructors, "renders without crashing", snapshot dumps,
tests that mock everything and assert the mocks were called, or tests added to
move a coverage number. They cost maintenance forever and catch nothing.

Follow the repo's existing test style and location. If the repo has no tests
for this kind of code, do not introduce a test framework as a side effect —
mention it in the report. More detail:
[`../engineering-standards/references/testing.md`](../engineering-standards/references/testing.md).

## 6. Verify — show that it works

Run what the project provides, in this order, and fix what you broke:
format → lint → typecheck → tests → build. Then exercise the change for real:
call the endpoint, run the command, open the page. "It compiles" is not
verification.

If something cannot be verified locally (needs credentials, a third-party
sandbox, production data), say exactly what was not verified and how to check
it.

## 7. Self-review the diff

Read `git diff` as if someone else wrote it:

- Does every changed line serve the task? Revert anything that does not.
- Any secrets, debug output, stray files, or unintended lockfile churn?
- Would a reviewer understand *why* from the code and names alone?
- Failure paths: what happens on bad input, timeout, empty result, duplicate
  request?

## 8. Ship — commit, push, open the merge request

Once verification and self-review pass, ship the change without waiting to be
asked:

0. **Check the size.** Over 500 changed lines (see step 3) means split, not
   ship.
1. **Commit** on the task branch. Stage only the files of this change by name
   (no `git add -A`), so stray and ignored files stay out. One focused commit,
   message in the repo's existing style.
2. **Push** the branch to `origin` with upstream tracking. Never force-push and
   never push to the default branch.
3. **Open a pull/merge request** against the default branch (`gh pr create` /
   `glab mr create`, per `git remote -v`). Title: the task or sub-task ID and
   name. Description: the report from step 9, including the changed-line count
   and, for a sub-task, which sub-tasks of the parent are done and which
   remain.

Stop there. **Do not merge** — review and merge belong to the user. If
verification failed or something could not be verified, do not ship a change
you would not defend: report instead, or open the request as a draft with the
gap stated at the top. If the user said not to commit or push for this task,
skip this step.

## 9. Report

Keep it short and factual:

- **What changed** — the behaviour, then the key files.
- **How it was verified** — commands run and their result; anything not
  verified.
- **Decisions and assumptions** — where you picked a default instead of asking.
- **Noticed, not done** — out-of-scope issues worth a follow-up.
- **Shipped** — the branch name, the merge request link and its size in
  changed lines; for a sub-task, what is left of the parent task.
