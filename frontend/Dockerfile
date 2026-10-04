# syntax=docker/dockerfile:1

# Bases are pinned by tag *and* digest: tags move, digests do not. Both are
# multi-arch indexes, so this builds on arm64 laptops and the amd64 prod VM alike.
ARG NODE_IMAGE=node:22-slim@sha256:48e4b67d85f87bd551df43704e24d252f56cc5f8e9718841aace50f19948f0f9
# nginx-unprivileged is the official image rebuilt to run as a normal user and
# listen above 1024, so the web container never needs root.
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6

# ---------------------------------------------------------------------------
# Build stage: type-check and bundle. Nothing from here ships except dist/.
# ---------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS build

WORKDIR /app

# Only the manifest and lockfile, so this layer is reused until dependencies
# actually change. `npm ci` installs exactly what package-lock.json pins and
# fails rather than updating it. Dev dependencies are needed here, vite,
# typescript and tailwind do the build, and none of them reach the final image.
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci

COPY . .

# The values that differ between environments. Both are compiled into the
# bundle, so both are public by definition: a URL or a flag belongs here, a
# credential never does. A build argument beats the matching `.env.production`
# entry, which is how one image build serves both environments.
#
# VITE_API_BASE_URL is empty by default, meaning "same origin as this page".
# VITE_APP_ENV defaults to prod, the build that forgets to say what it is
# shows no DEV badge, rather than showing one on the real product.
ARG VITE_API_BASE_URL=""
ARG VITE_APP_ENV="prod"
# Compiled into the bundle, like everything else here, and both are public by
# design: a DSN identifies a project to write reports to, not an account to
# read them from, and a commit hash is on the image's label anyway (T28.2).
# Empty means the SDK is never even downloaded.
ARG VITE_SENTRY_DSN=""
ARG VITE_GIT_SHA="unknown"
# The Product health dashboard an owner's Profile page links to (T41a).
# Empty hides the link.
ARG VITE_HEALTH_DASHBOARD_URL=""
# Cloudflare Turnstile's site key, public by design. Empty shows no bot check
# on signup and "forgot password", which is local.
ARG VITE_TURNSTILE_SITE_KEY=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_APP_ENV=${VITE_APP_ENV}
# Cloudflare Web Analytics' site token, public by design: it sits in the
# page. Read by `scripts/prerender.mjs`, which puts the beacon on the public
# pages only. Empty, the default and the local stack, adds nothing.
ARG CF_ANALYTICS_TOKEN=""
ENV CF_ANALYTICS_TOKEN=${CF_ANALYTICS_TOKEN}

# `npm run build` is `tsc -b && vite build`, so a type error fails the image
# build instead of shipping.
RUN npm run build

# ---------------------------------------------------------------------------
# Runtime stage: nginx and the static bundle. No node, no node_modules, no
# source, no lockfile.
# ---------------------------------------------------------------------------
FROM ${NGINX_IMAGE} AS runtime

ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="hr-mitra-frontend" \
      org.opencontainers.image.source="https://github.com/TestZucky/hr_mitra" \
      org.opencontainers.image.revision="${GIT_SHA}"

# **Alpine's own packages, brought up to date at build time.** The pinned digest
# above is the current `1.29-alpine` tag, and it still carries 36 fixed
# high-severity findings in openssl, curl, libxml2 and friends, the base image
# has not been rebuilt since Alpine published the patches, so there is no newer
# digest to move to (T27.1). Upgrading here is what keeps the scan gate
# meaningful; the pin still fixes *which* image this starts from, and the
# upgrade only ever moves packages forward within it.
#
# Before `USER` below, because the unprivileged image drops to 101 and apk
# needs root.
USER root
RUN apk upgrade --no-cache

# The entrypoint expands these two in the template below, and nothing else. The
# filter is a grep pattern over the environment: without it envsubst would also
# eat nginx's own $host and $request_uri if a variable of that name happened to
# be set. CSP_CONNECT_SRC joins PORT for T29.1b, it is not passed in, it is
# derived by the entrypoint script below from the values this image was built
# with, so the policy cannot disagree with the URL the bundle calls.
ENV PORT=8080 \
    NGINX_ENVSUBST_FILTER="^(PORT|CSP_CONNECT_SRC|API_UPSTREAM|NGINX_LOCAL_RESOLVERS|REAL_IP_FROM_DIRECTIVES)$"

# The hops whose `X-Forwarded-For` nginx believes (see nginx.conf). The private
# ranges and loopback by default, where an edge proxy on the same host or
# network sits; a deployment narrows this to its proxy's own address. Never a
# public range: from one of those the header is whatever the caller typed.
ENV REAL_IP_FROM="10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.1"

# The two build arguments the policy is derived from, carried into the runtime
# stage as environment so the entrypoint can read them. Redeclared because an
# ARG does not cross a stage boundary. Both are public by design: one is a URL,
# and a Sentry DSN identifies a project to write to, not an account to read.
ARG VITE_API_BASE_URL=""
ARG VITE_SENTRY_DSN=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_SENTRY_DSN=${VITE_SENTRY_DSN}

# Where `/api` goes (D11). A host and port rather than a URL, because it is
# spliced into `proxy_pass`, and substituted at start-up, so one image can be
# pointed at the API service of whichever environment runs it.
ENV API_UPSTREAM=api:8000

# Opts the base image into filling `NGINX_LOCAL_RESOLVERS` from the container's
# own `/etc/resolv.conf`. Its `15-local-resolvers.envsh` returns immediately
# without this, leaving the `resolver` line in nginx.conf unsubstituted and the
# container refusing to boot, which is a clear failure and an easy one to
# spend an hour on.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1

# `.envsh` rather than `.sh`: nginx's entrypoint *sources* the first and
# executes the second, and an export from a subprocess would not survive to
# reach envsubst. `10-` puts it before `20-envsubst-on-templates.sh`.
COPY --chmod=755 docker-entrypoint.d/10-csp-connect-src.envsh /docker-entrypoint.d/
COPY --chmod=755 docker-entrypoint.d/11-real-ip-from.envsh /docker-entrypoint.d/

COPY nginx.conf /etc/nginx/templates/default.conf.template

# Owned by root and world-readable: the nginx user serves these files but
# cannot rewrite them.
COPY --from=build --chown=root:root /app/dist /usr/share/nginx/html

# Already the default in this image; stated so a reader does not have to trust
# the base, and so a rebuild on a different base cannot quietly become root.
USER 101:101

EXPOSE 8080

# Earns its keep under plain Docker and compose; orchestrator probes supersede
# it. Fetching / proves nginx is up *and* that index.html was copied in.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["sh", "-c", "wget --quiet --spider --tries=1 http://127.0.0.1:${PORT}/"]

# Exec form via the base image's entrypoint, so nginx is the process that
# receives SIGTERM and stops on its own terms.
CMD ["nginx", "-g", "daemon off;"]
