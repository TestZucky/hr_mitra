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
make install   # dependencies for both apps, plus the git commit hooks
make check     # run every check CI runs
```

## Commands

`make help` lists every target. The Makefile only delegates — the real
configuration lives in `backend/pyproject.toml` and `frontend/package.json`.

| Target              | What it does                                            |
| ------------------- | ------------------------------------------------------- |
| `make install`      | Install all dependencies and the commit hooks           |
| `make format`       | Format all code                                         |
| `make format-check` | Verify formatting without writing                       |
| `make lint`         | Lint all code                                           |
| `make typecheck`    | Type-check all code                                     |
| `make test`         | Run all tests                                           |
| `make check`        | Everything CI runs: format-check, lint, typecheck, test |
| `make hooks`        | Run every commit hook against the whole repo            |
| `make run-backend`  | Backend dev server on http://localhost:8000             |
| `make run-frontend` | Frontend dev server on http://localhost:5173            |

Every target except `hooks` and the two `run-*` ones has `backend-` and
`frontend-` variants to run one side only, e.g. `make backend-test` or
`make frontend-lint`.

## Commit hooks

`make install` installs [pre-commit](https://pre-commit.com/) hooks, configured
in [.pre-commit-config.yaml](.pre-commit-config.yaml). On every commit they run
against **staged files only** and reject the commit when something is wrong:

- **Formatting and linting** — ruff on the backend, prettier and eslint on the
  frontend, through the same versions `make` uses. The formatters fix the file
  and fail the commit; re-stage and commit again.
- **Secrets** — [gitleaks](https://github.com/gitleaks/gitleaks) blocks keys and
  tokens, and `.env` files cannot be committed at all. Document new settings in
  `backend/.env.example` with a dummy value.
- **Hygiene** — trailing whitespace, missing final newline, merge-conflict
  markers, oversized files and invalid YAML/TOML/JSON.
- **Committing to `main`** is blocked; work on a branch.

`mypy` and the tests are deliberately left out so committing stays fast — they
run in `make check` and CI. `make hooks` runs everything against the whole repo.

To get past a hook you believe is wrong, `git commit --no-verify` works, but
`make check` and CI will still run: fix the cause rather than the symptom.
