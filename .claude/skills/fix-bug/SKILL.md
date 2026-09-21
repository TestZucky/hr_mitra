---
name: fix-bug
description: Diagnose and fix a bug, error, crash, failing test, regression or production incident by reproducing it, finding the root cause and applying the smallest fix plus a regression test. Use this whenever the user reports something broken or unexpected ("this throws…", "X is not working", "why is this failing", "getting a 500", "fix this error", a pasted stack trace or log, a failing CI job), even if they do not use the word "bug". Not for new functionality (use implement-task).
argument-hint: "[bug description, error message, ticket ID or link]"
---

# Fix a bug

A bug fix is done when the root cause is understood, the fix addresses that
cause, and something would fail if the bug came back. Patching the symptom —
a null check where the value should never have been null, a retry around a
race condition, a `try/catch` that hides the error — leaves the defect in place
and makes the next occurrence harder to find.

## 1. Pin down the symptom

Establish, from the report, logs or the user: what happened, what was expected,
where (environment, version, endpoint, input), and since when. Read the full
error and stack trace before forming a theory — the first application frame
and the *innermost* cause usually matter more than the top line.

## 2. Reproduce it

Get a reliable reproduction before changing code: a failing test, a curl
command, a script, or exact UI steps. A reproduction proves you are looking at
the real bug and later proves the fix works.

If it cannot be reproduced, do not guess-and-patch. Gather evidence instead:
add targeted logging, check recent deploys and changes (`git log`, `git
bisect` for regressions), compare the failing environment's config and data
with a working one. Say clearly that the cause is unconfirmed.

## 3. Find the root cause

Trace from the symptom back to the first place where reality diverged from
what the code assumed. Keep asking "why was that possible?" until the answer is
a specific defect: a missing validation, a wrong assumption about ordering or
nullability, an unhandled state, a race, a bad migration, a config difference.

Before fixing, state the cause in one or two sentences. If you cannot, you are
not ready to fix it.

Then check the blast radius: does the same flawed pattern exist elsewhere?
Was data already corrupted that needs a repair script? Did it leak anything?

## 4. Apply the smallest fix at the right layer

- Fix the cause where it lives, not at every place the symptom shows up.
- Keep the diff tight. No refactors, renames or cleanups riding along — they
  hide the fix in review and make a revert riskier. Note them for follow-up.
- Do not "fix" by swallowing the error, widening a type, loosening a
  validation, or adding a blanket retry, unless that genuinely is the correct
  behaviour and you can say why.
- If the right fix is large or risky and the bug is hurting users now, propose
  a minimal mitigation first and the proper fix as a second change.
- Data repair, if needed, is a separate reviewed script/migration — see
  [`../engineering-standards/references/database-changes.md`](../engineering-standards/references/database-changes.md).

## 5. Add one regression test

This is the one test that is almost always worth writing: it fails before the
fix and passes after. Write it at the level where the bug was observable, name
it after the behaviour (not the ticket number), and keep it to the one
scenario. Do not pad it with a suite of nearby cases that were never broken.

Skip the test only when it is impractical (pure config/infra issue, visual
glitch with no test harness) and say so.

## 6. Verify

Run the reproduction again — it must now pass. Run the surrounding test suite,
lint and typecheck to confirm nothing else moved. For failures that only showed
up in a deployed environment, state how to confirm the fix after deploy (log
line to look for, metric that should recover).

## 7. Ship — commit, push, open the merge request

Same rules as the `implement-task` skill: the fix lives on its own branch off
the default branch (`fix-<short-slug>`, created before the first edit), and
once it is verified you commit only this fix's files, push the branch and open
a pull/merge request with the report below as its description — without
waiting to be asked. The same 500-changed-line limit per merge request
applies; a fix that large is usually a sign the cause was patched in too many
places, or that a refactor is riding along — split it. Never force-push, never
push to the default branch, and **do not merge**. If the cause is unconfirmed
or the fix could not be verified, open it as a draft and say so at the top. If
the bug was found while working on a task branch and the fix belongs to that
task, commit it there instead of opening a second request.

## 8. Report

- **Symptom** — what was going wrong.
- **Root cause** — the actual defect, and why it was possible.
- **Fix** — what changed and why at that layer.
- **Verification** — reproduction before/after, tests run.
- **Follow-ups** — similar code at risk, data to repair, missing alert or log
  that would have caught this sooner.
- **Shipped** — the branch name and the merge request link.
