# Database changes

Contents: [Why this gets extra care](#why-this-gets-extra-care) ·
[Expand → migrate → contract](#expand--migrate--contract) ·
[Migration rules](#migration-rules) ·
[Risky operations and safe alternatives](#risky-operations-and-safe-alternatives) ·
[Backfills and data migrations](#backfills-and-data-migrations) ·
[Schema design](#schema-design) · [Queries](#queries) ·
[Rollback](#rollback) · [Review checklist](#review-checklist)

## Why this gets extra care

Application code can be rolled back in seconds. A dropped column, a bad
backfill or a table locked for ten minutes cannot. During any deploy, the old
and the new application version run **at the same time against the same
schema** — so every schema change must work with both.

Details below use PostgreSQL behaviour; MySQL notes are called out. Check the
project's actual database and version before relying on version-specific
behaviour.

## Expand → migrate → contract

Any change that is not purely additive is split across releases:

1. **Expand** — add the new column/table/index alongside the old. Old code
   keeps working.
2. **Migrate** — move over in steps, each its own release:
   - Deploy code that **writes both** old and new, still reading the old.
   - Once that rollout is complete (no instance writes only the old), backfill
     existing rows in batches. Backfilling earlier misses rows written by old
     instances.
   - Deploy code that **reads the new** — and keeps writing both, because
     instances from the previous release are still reading the old during this
     rollout.
   - Deploy code that stops writing the old.
3. **Contract** — once no running code touches the old structure, remove it in
   a later release (export it first if the data has value).

Renaming a column, changing a type, splitting a table and moving data all
follow this pattern. "Rename in one migration" breaks every old instance still
running during the deploy. Before doing any of it, ask whether the change is
worth four releases — often a rename is not.

## Migration rules

- **Backward compatible with the currently deployed app.** Never ship a schema
  change and the removal of code that depends on the old schema in the same
  release.
- **Never edit a migration that has been applied anywhere** (shared dev,
  staging, production, a teammate's machine). Migrations are an append-only
  log; fix mistakes with a new migration.
- **Separate schema changes from data changes.** DDL should be fast; backfills
  are slow. Mixing them holds locks for the duration of the data work.
- **Set a lock timeout before DDL on busy tables** — in PostgreSQL
  `SET LOCAL lock_timeout = '5s';` at the top of the migration's transaction (a
  few seconds is typical), with the migration retried on failure. An
  `ALTER TABLE` waiting for a lock queues *every* later query on that table
  behind it; failing fast and retrying is far better than a pile-up.
- **Locks are held until `COMMIT`, not until the statement ends.** In a
  transactional migration the strongest lock taken by any statement covers
  everything after it, so one cheap `ALTER` followed by a slow index build or
  `UPDATE` in the same transaction blocks the table for the slow part too.
  Keep each transactional migration to fast statements only.
- **One logical change per migration**, named for what it does.
- Generated migrations (ORM autogenerate) must be read line by line — they
  happily emit drops, renames-as-drop-and-add, and blocking index builds.
- Test against **production-like data volume**. Instant on 1,000 rows can mean
  minutes of lock on 100 million.

## Risky operations and safe alternatives

| Operation                                       | Why it is risky                                                                                 | Safe alternative                                                                                                                                                                                                  |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CREATE INDEX` on a live table                  | Blocks writes for the whole build                                                               | `CREATE INDEX CONCURRENTLY` — cannot run inside a transaction; on failure it leaves an `INVALID` index that must be dropped or rebuilt                                                                            |
| Add column with a **volatile** default          | Rewrites the whole table under `ACCESS EXCLUSIVE`                                               | Add nullable without default → backfill in batches → set default. A **constant** default is metadata-only since PostgreSQL 11, so "never add a default" is outdated advice — `ADD COLUMN … NOT NULL DEFAULT 'x'` is fast and also safe for old app instances, because the default fills the column they do not know about |
| Add a `NOT NULL` column **without** a default   | Inserts from the still-running old app version fail                                             | Give it a constant default, or add it nullable and tighten later                                                                                                                                                  |
| `SET NOT NULL` on an existing column            | Full-table scan under `ACCESS EXCLUSIVE`                                                        | `ADD CONSTRAINT … CHECK (col IS NOT NULL) NOT VALID` → `VALIDATE CONSTRAINT` (non-blocking) → `SET NOT NULL` (PG 12+ skips the scan when the validated check exists) → drop the check last                        |
| Add foreign key                                 | Scans all rows while holding `SHARE ROW EXCLUSIVE` on **both** tables (blocks writes, not reads); fails on any orphan row | Check for orphans first. `ADD CONSTRAINT … NOT VALID` (instant), then `VALIDATE CONSTRAINT` in a separate transaction — it takes only `SHARE UPDATE EXCLUSIVE`, which does not block reads or writes. Index the referencing column first |
| Add unique constraint                           | Builds a blocking unique index                                                                  | `CREATE UNIQUE INDEX CONCURRENTLY`, then `ADD CONSTRAINT … UNIQUE USING INDEX`                                                                                                                                    |
| Change a column's type                          | Rewrites table and indexes under `ACCESS EXCLUSIVE`                                             | Expand/contract: new column → dual-write → backfill → switch reads → drop old                                                                                                                                     |
| Rename column or table                          | Old app instances fail immediately; a code rollback is broken too                               | Question whether the rename is needed. If it is: expand/contract (new column, dual-write, backfill, switch reads, drop old)                                                                                        |
| Drop column or table                            | Old instances and ORMs with cached column lists error; data is gone                             | Release 1: stop reading/writing it (mark ignored in the ORM). Release 2: drop it. Take a backup/export first if the data has any value                                                                             |
| One big `UPDATE`/`DELETE`                       | Long locks, WAL/replication lag, table bloat, timeout mid-run                                   | Batch by primary-key range, commit per batch, throttle, make it resumable                                                                                                                                         |
| MySQL `ALTER TABLE` falling back to `COPY`      | Rebuilds the table and blocks writes                                                            | Request `ALGORITHM=INSTANT`/`INPLACE` explicitly so it fails instead of silently copying; use `gh-ost` or `pt-online-schema-change` for what MySQL cannot do online                                                |

## Backfills and data migrations

- Run outside the schema migration's transaction, in **batches** with a pause
  between them, watching replication lag.
- **Idempotent and resumable** — it will be interrupted. Track progress by key
  range; never assume a single clean run.
- Dry-run first and report the affected row count; compare with expectation
  before running for real.
- For destructive data fixes, snapshot the affected rows first.
- Application code that must work before, during and after the backfill should
  tolerate both old and new data shapes.

## Schema design

- **Constraints belong in the database**, not only in application code: `NOT
  NULL`, foreign keys, unique, check. Application validation gets bypassed by
  scripts, races and future services.
- **Types**: money as integer minor units or `numeric`, never float.
  Timestamps as `timestamptz` stored in UTC. Enumerations as a check constraint
  or lookup table when values will change (native enums are awkward to alter).
  `text` over arbitrary `varchar(n)` unless the limit is a real business rule.
- **Keys**: `bigint` identity is compact and index-friendly; random UUIDv4
  fragments indexes. When IDs must be generated outside the database or must
  not be guessable, prefer time-ordered UUIDv7/ULID. Never expose sequential
  internal IDs where enumeration matters.
- **Index every foreign key** and every column set used to filter, join or
  sort in a new query. Unindexed foreign keys make parent deletes/updates scan
  the child table. Do not add indexes speculatively — each one slows writes.
- **Uniqueness under concurrency** is enforced with a unique index, not a
  "check then insert" in code.
- **Soft delete** (`deleted_at`) breaks unique constraints and forces every
  query to remember a filter. If you need it, use partial unique indexes
  (`WHERE deleted_at IS NULL`) and a default scope — or prefer an archive
  table.
- `created_at`/`updated_at` on every table; consider who-changed-what audit
  columns for sensitive entities.
- **Personal data**: flag every new column holding personal or sensitive data
  (in this product: candidate contact details, CVs, call transcripts, salary).
  Decide up front on access control, encryption, retention and deletion —
  retrofitting is far harder.
- Multi-tenant data carries a tenant key on every table and in every index and
  query.

## Queries

- **No unbounded queries**: every list has a limit and pagination (keyset over
  offset for large tables). `SELECT *` on wide tables and "load all then filter
  in memory" do not survive real data.
- **N+1**: a query inside a loop over query results. Eager-load or batch.
- Run `EXPLAIN (ANALYZE)` on new non-trivial queries against realistic data;
  watch for sequential scans on large tables.
- **Parameterized queries only** — never build SQL by string concatenation.
- **Transactions**: group writes that must succeed together; keep them short;
  never hold one across a network call. Know the isolation level and handle
  serialization/deadlock retries. Use row locks (`SELECT … FOR UPDATE`) or
  optimistic versioning where concurrent updates can lose writes.
- Set statement timeouts and size the connection pool deliberately — more
  connections is not more throughput.

## Rollback

Every migration answers "how do we undo this?" before it merges:

- Additive change → the down migration drops what was added.
- Destructive or data change → a generated "down" cannot restore data. Write
  the actual plan: backup/export taken, restore steps, who decides. Often the
  honest answer is "roll forward with a fix", and the change should be shaped
  so that is safe (that is what expand/contract buys you).

## Review checklist

- [ ] Works with the previously deployed app version (rolling deploy safe)
- [ ] No already-applied migration was edited
- [ ] No blocking operation on a large/hot table; concurrent/`NOT VALID`
      variants used; `lock_timeout` set
- [ ] Destructive steps (drop/rename/type change) follow expand → contract
      across releases
- [ ] Backfill is batched, idempotent, resumable, outside the DDL transaction
- [ ] Correct types; constraints in the database; FK and query columns indexed
- [ ] New queries are bounded, free of N+1, parameterized; plan checked
- [ ] Transaction boundaries and concurrency behaviour are correct
- [ ] Personal/sensitive columns identified with a retention and access plan
- [ ] Rollback path written down; tested on production-like volume

## Further reading

PostgreSQL docs (`ALTER TABLE`, `CREATE INDEX`, explicit locking) ·
strong_migrations README · GitLab, "Avoiding downtime in migrations" · Martin
Fowler, "Parallel Change" and "Evolutionary Database Design" · MySQL 8.4
reference manual, InnoDB online DDL
