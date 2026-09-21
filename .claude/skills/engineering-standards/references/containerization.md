# Containerization and deployment readiness

Contents: [Image](#building-the-image) · [Secrets](#secrets-in-builds) ·
[Runtime](#runtime-behaviour) · [Configuration](#configuration) ·
[Hardening](#hardening) · [Local development](#local-development) ·
[CI/CD](#cicd) · [Example](#example-dockerfile) ·
[Review checklist](#review-checklist)

The aim: **build one image, promote that same image through every environment,
configure it from outside, and be able to stop or replace it at any moment
without losing work.**

## Building the image

- **Multi-stage build.** Compile/install in a build stage; copy only the
  runtime artifacts into a minimal final stage. Compilers, dev dependencies,
  source and caches never ship. This is the biggest lever on both image size
  and attack surface.
- **Small, pinned base image.** Prefer slim/distroless/minimal bases — fewer
  packages, fewer CVEs. Pin by tag **and digest** (`node:22-slim@sha256:…`):
  tags are mutable, only the digest is reproducible. Let Renovate/Dependabot
  bump the pin so it does not rot. Never `latest`.
- **Order layers from least to most frequently changing**: copy the dependency
  manifest and lockfile → install → copy source → build. Source edits then
  reuse the cached dependency layer.
- **Deterministic installs from the lockfile**: `npm ci`, `pnpm install
  --frozen-lockfile`, `pip install --require-hashes`, `uv sync --frozen`,
  `poetry install --no-root` with a lock, `go mod download`. Production stage
  excludes dev dependencies.
- **`.dockerignore`** keeps `.git`, `node_modules`, build output, `.env*`,
  local data and editor files out of the build context — faster builds and no
  accidentally baked-in secrets.
- One concern per image (one process). Web, worker and migration runner may
  share an image but run as separate containers with different commands.
- Clean up in the same layer you install in (`apt-get install … && rm -rf
  /var/lib/apt/lists/*`); a later `rm` does not shrink earlier layers.
- Label the image with source revision and version (OCI labels) so a running
  container can be traced back to a commit.

## Secrets in builds

`ARG` and `ENV` values are stored in image history and can be read by anyone
who can pull the image. Never pass tokens that way and never `COPY` a `.env` or
credentials file. For private registries use BuildKit secret mounts, which
exist only for that one `RUN`:

```dockerfile
RUN --mount=type=secret,id=npm_token \
    NPM_TOKEN="$(cat /run/secrets/npm_token)" npm ci
```

Runtime secrets are injected by the platform (environment, mounted files, a
secret manager), never baked in.

## Runtime behaviour

- **Exec-form entrypoint**: `CMD ["node", "dist/server.js"]`, not
  `CMD node dist/server.js`. Shell form makes `/bin/sh` PID 1, which does not
  forward `SIGTERM`, so graceful shutdown never runs and the container is
  killed after the grace period. If the process spawns children, add an init
  (`tini`, `docker run --init`). Avoid `npm start` as the entrypoint for the
  same reason.
- **Graceful shutdown on `SIGTERM`**: fail readiness → stop accepting new work
  → drain in-flight requests/jobs → close pools → exit, all within the
  orchestrator's grace period (Kubernetes default 30 s, shared with any
  `preStop` hook).
- **Stateless and disposable.** No local session state, uploads or caches that
  matter — use the database, object storage or a cache service. Containers are
  replaced, not repaired.
- **Logs to stdout/stderr**, never to files inside the container.
- **Fast startup**, and fail fast with a clear message when required config is
  missing.
- **Health endpoints**: liveness (process not stuck; **no** dependency checks —
  otherwise a slow database causes restart storms), readiness (able to serve;
  may check critical dependencies), and a startup probe for slow boots. A
  Dockerfile `HEALTHCHECK` is useful for plain Docker/Compose; orchestrator
  probes replace it in Kubernetes.
- **Database migrations run as a separate, explicit step** (job, release
  phase, init container) — not on every container start, where N replicas race
  each other and a bad migration blocks all of them from booting.
- Set CPU/memory requests and limits in the orchestrator, and make the runtime
  respect the container limit (JVM/Node heap sizing, worker counts).

## Configuration

- Everything that varies between environments comes from the environment:
  URLs, credentials, feature flags, log level. The image is identical in dev,
  staging and production.
- Read config in one module, validate it at startup, and export a typed config
  object. Do not scatter `process.env`/`os.environ` reads through the code.
- Document every variable in `.env.example` (or the project's equivalent) with
  a safe dummy value.
- Frontend builds: values compiled into the bundle are public and fixed at
  build time. Prefer runtime injection for per-environment values if the same
  image must serve several environments.

## Hardening

- **Run as a non-root user** with an explicit UID/GID (`USER 10001:10001`);
  make app files owned by root and read-only to that user where possible.
- Read-only root filesystem with `tmpfs` for the few writable paths; drop all
  Linux capabilities and add back only what is needed; `no-new-privileges`.
- No SSH, package managers, shells or debugging tools in the final image if
  the base allows it.
- Scan images in CI (Trivy, Grype, Snyk, Docker Scout) and rebuild regularly to
  pick up base-image patches.
- Never mount the Docker socket into an application container.

## Local development

- A `compose.yaml` that starts the app and its backing services (database,
  cache, queue, mail catcher) with **the same major versions as production**,
  health checks, and `depends_on: condition: service_healthy`.
- Named volumes for data; bind-mount source only in the dev override.
- Dev conveniences (hot reload, debug ports, seed data) live in an override
  file or a `dev` build target — not in the production image.
- One command from clone to running app, documented in the README.

## CI/CD

- Pipeline: lint → typecheck → test → build image → scan → push → deploy.
  Build **once**; tag with the immutable commit SHA (plus a version tag);
  deploy by digest or SHA, never by a moving tag.
- Deployments are rolling or blue/green with automatic rollback on failed
  readiness, which is why schema changes must be backward compatible
  ([`database-changes.md`](database-changes.md)).
- CI credentials are scoped, short-lived (OIDC where available) and never
  echoed.

## Example Dockerfile

A Node service; the same shape applies to other stacks.

```dockerfile
# syntax=docker/dockerfile:1
FROM node:22-slim@sha256:<digest> AS base
WORKDIR /app

FROM base AS deps
COPY package.json package-lock.json ./
RUN npm ci

FROM deps AS build
COPY . .
RUN npm run build && npm prune --omit=dev

FROM base AS runtime
ENV NODE_ENV=production
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY --from=build /app/package.json ./
USER 10001:10001
EXPOSE 3000
CMD ["node", "dist/server.js"]
```

## Review checklist

- [ ] Multi-stage; final image has no build tools, dev dependencies or source
      it does not need
- [ ] Base image minimal and pinned (tag + digest); no `latest`
- [ ] Lockfile-based install; dependency layer before source copy
- [ ] `.dockerignore` excludes `.git`, dependencies, build output, `.env*`
- [ ] No secrets in `ARG`/`ENV`/`COPY`; build secrets via secret mounts
- [ ] Non-root `USER`; exec-form `CMD`/`ENTRYPOINT`; handles `SIGTERM`
- [ ] Config from environment, validated at startup, documented
- [ ] Logs to stdout; no state on the container filesystem
- [ ] Liveness and readiness are distinct; liveness checks no dependencies
- [ ] Migrations run as an explicit step, not on every start
- [ ] Compose file mirrors production versions and has health checks

## Further reading

Docker docs, "Building best practices" and "Build secrets" · OWASP Docker
Security Cheat Sheet · Kubernetes docs (probes, pod lifecycle and termination,
resource management) · The Twelve-Factor App
