# HR Mitra — Backend

Python 3.13 + FastAPI + Pydantic v2. PostgreSQL (SQLAlchemy 2 + Alembic) arrives
with the database task.

## Getting started

Requires [uv](https://docs.astral.sh/uv/); it installs the right Python for you.

```bash
uv sync                  # create .venv and install dependencies
cp .env.example .env     # local configuration
uv run uvicorn app.main:create_app --factory --reload   # http://localhost:8000/docs
```

## Commands

| Command                        | What it does                           |
| ------------------------------ | -------------------------------------- |
| `uv run ruff format .`         | Format                                 |
| `uv run ruff format --check .` | Verify formatting without writing      |
| `uv run ruff check .`          | Lint (add `--fix` to autofix)          |
| `uv run mypy`                  | Type-check (strict)                    |
| `uv run pytest`                | Tests                                  |
| `uv add <package>`             | Add a dependency (`--dev` for tooling) |

## Project structure

```
app/
├── main.py           create_app() — the application factory
└── core/             Cross-cutting infrastructure
    └── config.py     Settings, loaded and validated at startup
tests/
```

## Configuration

All configuration comes from environment variables, declared in
`app/core/config.py` and documented in `.env.example`. Locally they are read
from `.env`; deployed environments set real environment variables.

- The app validates its configuration at startup and **refuses to boot** when a
  value is missing or invalid. The error names the variable, never its value.
- Defaults are the production-safe ones (for example, API docs are off). A
  setting with no safe default gets no default.
- When adding a setting: add the field to `Settings`, add it to `.env.example`
  with a dummy value, and never commit a real secret.
