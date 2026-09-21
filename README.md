# hr_mitra

HR Mitra — AI-assisted hiring: job openings, CV screening and AI phone screens.

## Repository layout

| Path        | Description                                                               |
| ----------- | ------------------------------------------------------------------------- |
| `frontend/` | React + TypeScript web app. See [frontend/README.md](frontend/README.md). |
| `backend/`  | Python + FastAPI API. See [backend/README.md](backend/README.md).         |

## Getting started

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python) and Node 22+.

```bash
make install   # install backend and frontend dependencies
make check     # run every check CI runs
```

## Commands

`make help` lists every target. The Makefile only delegates — the real
configuration lives in `backend/pyproject.toml` and `frontend/package.json`.

| Target              | What it does                                            |
| ------------------- | ------------------------------------------------------- |
| `make install`      | Install all dependencies                                |
| `make format`       | Format all code                                         |
| `make format-check` | Verify formatting without writing                       |
| `make lint`         | Lint all code                                           |
| `make typecheck`    | Type-check all code                                     |
| `make test`         | Run all tests                                           |
| `make check`        | Everything CI runs: format-check, lint, typecheck, test |
| `make run-backend`  | Backend dev server on http://localhost:8000             |
| `make run-frontend` | Frontend dev server on http://localhost:5173            |

Every target except the two `run-*` ones has `backend-` and `frontend-` variants
to run one side only, e.g. `make backend-test` or `make frontend-lint`.
