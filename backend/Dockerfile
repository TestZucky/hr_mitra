# syntax=docker/dockerfile:1

# Bases are pinned by tag *and* digest: tags move, digests do not. Both are
# multi-arch indexes, so this builds on arm64 laptops and amd64 Cloud Run alike.
ARG PYTHON_IMAGE=python:3.13-slim@sha256:8d9d0b8bcf6506481eae4907c18f5e3e7902e629f5f6d684f9e7c32e85e3ddf0
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.10.9@sha256:10902f58a1606787602f303954cea099626a4adb02acbac4c69920fe9d278f82

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------------------
# Build stage: resolve the virtualenv. Nothing from here ships except /app/.venv.
# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS build

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Only the manifest and lockfile, so this layer is reused until dependencies
# actually change. --frozen fails rather than silently re-resolving uv.lock;
# --no-dev leaves ruff, mypy, pytest and pre-commit out of the image.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# ---------------------------------------------------------------------------
# Runtime stage: the interpreter, the virtualenv and app/. No uv, no compilers,
# no dev dependencies, no tests.
# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime

ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="hr-mitra-backend" \
      org.opencontainers.image.source="https://github.com/TestZucky/hr_mitra" \
      org.opencontainers.image.revision="${GIT_SHA}"

# The label above is for whoever inspects the image; this is for the process,
# which reports it as the release an error came from (T28.2).
ENV GIT_SHA=${GIT_SHA} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

# Files stay owned by root and world-readable: the app user can read them but
# cannot modify its own code, and the container can run with a read-only rootfs.
COPY --from=build /app/.venv /app/.venv
COPY app ./app
# Migrations ship with the image so a deployed environment runs the revisions
# that belong to the code it is running — as its own release step, never on start.
COPY alembic.ini ./
COPY alembic ./alembic

# **The base image's pip and setuptools are removed.** The application runs out
# of `/app/.venv`, which `uv` builds without either of them, so nothing here
# uses the interpreter's own installer — and leaving it in ships the copies of
# `msgpack` and `setuptools` that pip vendors, which is where the only
# high-severity findings in this image came from (T27.1). An image with no
# package installer is also one an attacker who reaches it cannot install
# anything with.
RUN python -m pip uninstall --yes --quiet pip setuptools 2>/dev/null || true; \
    rm -rf /usr/local/lib/python3.13/site-packages/pip \
           /usr/local/lib/python3.13/site-packages/pip-* \
           /usr/local/lib/python3.13/site-packages/setuptools \
           /usr/local/lib/python3.13/site-packages/setuptools-* \
           /usr/local/lib/python3.13/site-packages/pkg_resources \
           /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.13

# A fixed UID/GID so file ownership means the same thing on every host.
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --no-create-home app
USER 10001:10001

EXPOSE 8000

# Liveness only — no dependency checks, so a slow database cannot restart every
# instance at once. Orchestrator probes supersede this; it earns its keep under
# plain Docker and compose. urllib avoids shipping curl just to poll a URL.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request;urllib.request.urlopen(f\"http://127.0.0.1:{os.environ['PORT']}/health/live\",timeout=2)"]

# Exec form: python is PID 1 and receives SIGTERM directly, so the 25 second
# drain in app/__main__.py actually runs instead of the container being killed.
CMD ["python", "-m", "app"]
