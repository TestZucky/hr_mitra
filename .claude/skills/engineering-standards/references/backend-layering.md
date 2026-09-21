# Backend layering

Contents: [The layers](#the-layers) · [One folder per feature](#one-folder-per-feature) ·
[Crossing between features](#crossing-between-features) ·
[What goes wrong without this](#what-goes-wrong-without-this) ·
[Review checklist](#review-checklist)

Every backend change follows the same path, in this order, and a request only
ever travels **downwards**:

```
routes  →  resource  →  service  →  repository  →  model
```

A layer may call the one directly below it. It may not call upwards, and it may
not skip a layer — a route that runs a query, or a service that returns an ORM
object to the client, is the thing this rule exists to prevent.

## The layers

| Layer          | File           | Holds                                                                               | Must not                                                              |
| -------------- | -------------- | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| **routes**     | `routes.py`    | The router: path, method, status code, dependencies, auth. Wiring only               | Contain business rules, build queries, or touch the ORM                |
| **resource**   | `resource.py`  | The HTTP contract — request and response schemas, and the mapping to/from the domain | Contain business rules; leak an ORM object or a column name to clients |
| **service**    | `service.py`   | The business rules: what is allowed, what happens in what order, what it means       | Know about HTTP (status codes, headers, `Request`) or write SQL        |
| **repository** | `repository.py`| Every query and write for this feature, always scoped to the owner                    | Contain business rules, or return HTTP-shaped data                     |
| **model**      | `model.py`     | The table: columns, constraints, indexes, relationships                              | Contain queries, business rules or serialization                       |

Two rules that follow from the table and are worth stating on their own:

- **The ORM stops at the repository.** A service receives and returns domain
  objects or plain data; a model instance never reaches `resource.py` or a
  client. That is what keeps a column rename from becoming an API change.
- **HTTP stops at the resource.** A service raises a domain error
  (`app/core/errors.py`); turning it into a status code is the edge's job. That
  is what lets the same service be called by a worker or a CLI.

A layer that would be empty is left out, not filled with pass-through code: a
read-only endpoint whose service does nothing but forward to the repository
does not need a service file yet. Add it when there is a rule to put in it.

## One folder per feature

A feature owns all of its files, so it reads like a small service of its own
and can be understood — or moved out — without a tour of the whole codebase:

```
app/features/jobs/
├── __init__.py
├── routes.py
├── resource.py
├── service.py
├── repository.py
└── model.py
```

Group by feature, never by layer. `app/services/` and `app/repositories/`
holding one file per feature each means every change touches five directories
and no directory tells you what the application does.

Shared infrastructure — settings, database session, error types, logging,
health — stays in `app/core/`. Something belongs there only when two features
already use it; until then it lives in the feature that needs it.

## Crossing between features

One feature calls another **only through that feature's service**. Importing
another feature's repository or model is how two features quietly become one.

If two features need each other in both directions, that is a design problem,
not an import problem: move the shared rule down into a third feature or into
`app/core/`, rather than adding a back-reference.

A foreign key across features is fine — `applications.job_id` points at
`jobs.id` — but the application repository does not query the `jobs` table. It
asks the jobs service.

## What goes wrong without this

Each of these is a real, recurring cost, not a style preference:

- **Queries in route handlers** cannot be reused, cannot be tested without an
  HTTP client, and are where a missing owner filter turns into a data leak.
- **ORM objects returned to clients** make every column rename a breaking API
  change, and quietly expose columns nobody meant to publish — a password hash,
  an internal status, another tenant's id.
- **Business rules in two layers** drift. The endpoint and the background job
  that both "close a job" stop agreeing about what that means.
- **Layer-first folders** make a feature impossible to see whole, so the second
  implementation of the same rule is added without anyone noticing the first.

## Review checklist

- [ ] The feature has its own folder; new files sit in it, not in a shared
      `services/` or `models/` directory
- [ ] The call path is routes → resource → service → repository → model, with no
      layer skipped and no upward call
- [ ] No query or ORM import outside `repository.py` and `model.py`
- [ ] No model instance crosses `resource.py` on its way to a client
- [ ] No status code, header or `Request` below `resource.py`
- [ ] Every repository read and write is scoped to the owner
- [ ] Another feature is reached through its service, never its repository or
      model
- [ ] No empty pass-through layer added just to complete the set
