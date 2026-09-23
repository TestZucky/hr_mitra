#!/usr/bin/env sh
# Does the built SPA still contain no inline script or style?
#
# **The premise the content security policy rests on** (T29.1b). `script-src
# 'self'` works without a nonce or a hash only because Vite emits every script
# and stylesheet as a file. A plugin that starts inlining one — a critical-CSS
# step, an analytics snippet, `build.cssCodeSplit` turned off — would be
# silently blocked by the browser, and the symptom is a blank page in
# production rather than a failing build here.
#
# Runs against `frontend/dist`, so `npm run build` has to have happened first.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
HTML="$ROOT/frontend/dist/index.html"

if [ ! -f "$HTML" ]; then
    echo "no $HTML — run 'npm --prefix frontend run build' first" >&2
    exit 2
fi

status=0

# A <script> with anything between the tags, as opposed to one that only
# carries a src. `tr` first, because the tag and its content can be on
# different lines and grep works a line at a time.
if tr '\n' ' ' < "$HTML" | grep -qE '<script[^>]*>[[:space:]]*[^[:space:]<]'; then
    echo "inline <script> in the built HTML — 'script-src self' will block it" >&2
    status=1
fi

if tr '\n' ' ' < "$HTML" | grep -qE '<style[^>]*>[[:space:]]*[^[:space:]<]'; then
    echo "inline <style> in the built HTML" >&2
    status=1
fi

if [ "$status" -eq 0 ]; then
    echo "No inline script or style in the built HTML — the policy's premise holds."
fi
exit "$status"
