#!/usr/bin/env bash
# On the load-test VM, from the repo: build, migrate, start, seed accounts.
#   tools/load_test/up.sh 50
set -euo pipefail
cd "$(dirname "$0")/../.."
accounts="${1:-50}"

if grep -q 'CHANGE_ME' .env.prod; then
    echo ".env.prod still has CHANGE_ME" >&2
    exit 1
fi
if grep -q 'hrmitra.online' .env.prod || ! grep -q '^EMAIL_PROVIDER=log' .env.prod; then
    echo ".env.prod is not the load-test settings (copy .env.loadtest.example)" >&2
    exit 1
fi

GIT_SHA="$(cat .git_sha 2>/dev/null || echo loadtest)"
export GIT_SHA
compose() {
    docker compose -f compose.prod.yaml -f compose.loadtest.yaml --env-file .env.prod "$@"
}

compose build
compose up --detach --wait db redis
compose run --rm api alembic upgrade head
compose up --detach --wait --remove-orphans
compose exec -T api python -m app.load_seed "$accounts"

domain="$(grep '^DOMAIN=' .env.prod | cut -d= -f2)"
for attempt in $(seq 1 60); do
    if curl --silent --fail --max-time 5 "https://$domain/api/health/ready" >/dev/null; then
        echo "Ready: https://$domain with $accounts accounts"
        exit 0
    fi
    sleep 2
done
echo "https://$domain/api/health/ready did not answer" >&2
exit 1
