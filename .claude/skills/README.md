# Project skills for Claude Code

Claude Code loads these automatically when a request matches, or you can call
one directly as a slash command.

| Skill                   | Use it for                                                         | Invoke                          |
| ----------------------- | ------------------------------------------------------------------ | ------------------------------- |
| `engineering-standards` | The standards everything else builds on (see below)                | loaded on demand                |
| `implement-task`        | Building a feature or ticket with the smallest correct change      | `/implement-task <task>`        |
| `fix-bug`               | Reproduce → root cause → minimal fix → regression test             | `/fix-bug <error or ticket>`    |
| `review-mr`             | Reviewing an MR/PR, a branch, or uncommitted work                  | `/review-mr [number or branch]` |
| `review-db-change`      | Reviewing or writing migrations, schema changes, backfills, queries | `/review-db-change [file]`      |

`engineering-standards/references/` holds one guide per topic, read only when a
change touches that area: `error-handling`, `logging-observability`,
`database-changes`, `testing`, `security`, `containerization`, `api-design`,
`code-review`.

The house rules that run through all of them:

- Every merge request stays small enough to review in one sitting; bigger
  tasks are split into sub-tasks, one branch and one request each. (The fixed
  500-changed-line limit is lifted for now and will come back later.)
- Do the minimal task needed — no speculative abstractions, no drive-by
  refactors; note follow-ups instead of doing them.
- Write only tests that protect real behaviour; no coverage padding.
- Treat database changes as the riskiest part of any change.
- The repository's existing conventions win over general preference.

To change a rule, edit the relevant file and open a merge request like any
other change. To use these skills in every project, copy the folders to
`~/.claude/skills/`.
