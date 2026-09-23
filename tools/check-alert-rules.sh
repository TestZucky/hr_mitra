#!/usr/bin/env sh
# Does `ops/alerts.yaml` actually parse as Prometheus rules?
#
# `backend/tests/test_alerts.py` asks a different question — whether the metric
# *names* in the file are ones the product publishes — and it asks it with a
# regex, because that is enough to catch a rename. What a regex cannot catch is
# an expression that is not valid PromQL: a missing bracket parses as a metric
# name nothing publishes at worst, and as nothing at all at best, and the suite
# stays green either way.
#
# That failure is the bad one. A rule that cannot be parsed is a rule the server
# never loads, and an alert that never fires looks exactly like a system that is
# healthy — which is the thing `alerts.yaml` says at the top it exists to avoid.
#
# So this runs the real parser: `promtool` is Prometheus's own CLI, shipped in
# the same image as the server, so the answer comes from the code that would
# load the file rather than from an imitation of it.
#
# **What it does not check**: whether a rule is *right*. `rate()` on a gauge, a
# threshold off by a factor of ten, a label that never exists — all parse. Those
# stay unverified until there is somewhere to run them (D7).
set -eu

# Pinned by tag and digest, like every image in compose.yaml: a tag can come to
# mean a different build later, and a check that silently changes is a check
# nobody can reason about.
IMAGE="prom/prometheus:v3.6.0@sha256:76947e7ef22f8a698fc638f706685909be425dbe09bd7a2cd7aca849f79b5f64"

# From the script, not the caller's directory, so this works from anywhere.
ROOT=$(cd "$(dirname "$0")/.." && pwd)

exec docker run --rm --volume "$ROOT/ops:/ops:ro" --entrypoint promtool \
  "$IMAGE" check rules /ops/alerts.yaml
