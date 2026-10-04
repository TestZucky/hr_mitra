#!/usr/bin/env bash
# Deploy what is on `main` to the prod VM: pull, build, migrate, start, check.
# Run on the VM from /opt/hr-mitra as the deploy user: `ops/prod/deploy.sh`.
# docs/deploy-prod.md is the whole runbook.
#
# Safe to run again: every step either does nothing or does the same thing.
# If the migration fails, nothing new has started and the old containers keep
# serving.
set -euo pipefail

cd "$(dirname "$0")/../.."

if [ ! -f .env.prod ]; then
    echo ".env.prod is missing: copy .env.prod.example and fill it in first" >&2
    exit 1
fi
if grep -q '^[A-Z_]*=CHANGE_ME' .env.prod; then
    echo ".env.prod still has CHANGE_ME in:" >&2
    grep '^[A-Z_]*=CHANGE_ME' .env.prod | cut -d= -f1 >&2
    exit 1
fi

git pull --ff-only
GIT_SHA="$(git rev-parse HEAD)"
export GIT_SHA

compose() {
    docker compose -f compose.prod.yaml --env-file .env.prod "$@"
}

echo "Building $GIT_SHA"
compose build

echo "Starting the database and Redis"
compose up --detach --wait db redis

echo "Migrating"
compose run --rm api alembic upgrade head

echo "Starting everything"
compose up --detach --wait --remove-orphans

# Tells Bing and the other IndexNow search engines that the public pages may
# have changed, so they re-read them within hours rather than whenever they
# next pass. The pages are the sitemap's. The key is public by design: the
# engines check it against https://<domain>/indexnow-key.txt, which only this
# site's owner could have put there. Never fails a deploy that is already live.
ping_indexnow() {
    local domain="$1" key urls
    key="$(cat frontend/public/indexnow-key.txt)"
    urls="$(curl --silent --fail --max-time 10 "https://$domain/sitemap.xml" \
        | grep -o '<loc>[^<]*' | sed 's/<loc>//; s/.*/"&"/' | paste -sd, -)" || urls=""
    if [ -z "$urls" ]; then
        echo "IndexNow: skipped, the sitemap could not be read" >&2
        return 0
    fi
    curl --silent --max-time 10 --output /dev/null --write-out "IndexNow: HTTP %{http_code}\n" \
        --header "Content-Type: application/json; charset=utf-8" \
        --data "{\"host\":\"$domain\",\"key\":\"$key\",\"keyLocation\":\"https://$domain/indexnow-key.txt\",\"urlList\":[$urls]}" \
        https://api.indexnow.org/indexnow || echo "IndexNow: not reached" >&2
}

# The deploy is not done until the site answers over HTTPS through Caddy.
domain="$(grep '^DOMAIN=' .env.prod | cut -d= -f2)"
for attempt in $(seq 1 30); do
    if curl --silent --fail --max-time 5 "https://$domain/api/health/ready" >/dev/null; then
        echo "Live: https://$domain ($GIT_SHA)"
        docker image prune --force >/dev/null
        ping_indexnow "$domain"
        exit 0
    fi
    sleep 2
done

echo "https://$domain/api/health/ready did not answer; see: docker compose -f compose.prod.yaml --env-file .env.prod logs --tail 100" >&2
exit 1
