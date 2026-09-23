#!/usr/bin/env sh
# Are any of the dependencies this project pins known to be vulnerable?
#
# **The image scans do not answer this for JavaScript.** The web image is nginx
# plus compiled static files — `node_modules` never ships — so scanning it
# reports Alpine packages and nothing else. Every npm dependency, including the
# ones compiled into the bundle a browser runs, is invisible to it.
#
# Python is covered by the API image only by accident, because that image
# happens to ship `/app/.venv`. Dev dependencies are in neither image, and are
# scanned nowhere at all, while running in CI with the repository checked out.
#
# So this reads the lockfiles instead: one scan, both ecosystems, both
# dependency groups.
#
# **`--include-dev-deps` is not optional here.** Trivy suppresses development
# dependencies by default and says so in a line nobody reads, which would have
# made this gate silently narrower than the sentence describing it — and dev
# dependencies are exactly the ones no image scan can reach, because they ship
# in neither image while running in CI against a checked-out repository.
#
# Same tool and same thresholds as the image scans in `.github/workflows/ci.yml`
# — HIGH and CRITICAL, fixed only. A CVE with no patch available is not
# something a pull request can act on, and a gate nobody can pass is a gate
# that gets switched off.
set -eu

# Pinned by digest, like every other image this repo runs. `latest` for a
# vulnerability scanner would mean the gate changes under you.
IMAGE="aquasec/trivy:0.74.0@sha256:62b1e65e8869bc4b4c6aa4fa2b21595256c7c2f6018a9d9ad61caf87187c1969"

ROOT=$(cd "$(dirname "$0")/.." && pwd)

# The installed trees are skipped so this reads `uv.lock` and
# `package-lock.json` — what is pinned, rather than what one machine happens to
# have unpacked. Neither exists on a CI checkout anyway.
exec docker run --rm --volume "$ROOT:/repo:ro" "$IMAGE" \
    fs /repo \
    --scanners vuln \
    --quiet \
    --include-dev-deps \
    --severity HIGH,CRITICAL \
    --ignore-unfixed \
    --ignorefile /repo/.trivyignore.yaml \
    --skip-dirs frontend/node_modules \
    --skip-dirs backend/.venv \
    --exit-code 1
