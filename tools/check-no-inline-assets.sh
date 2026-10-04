#!/usr/bin/env sh
# Does the built SPA still contain no inline script or style?
#
# **The premise the content security policy rests on** (T29.1b). `script-src
# 'self'` works without a nonce or a hash only because Vite emits every script
# and stylesheet as a file. A plugin that starts inlining one, a critical-CSS
# step, an analytics snippet, `build.cssCodeSplit` turned off, would be
# silently blocked by the browser, and the symptom is a blank page in
# production rather than a failing build here.
#
# Runs against `frontend/dist`, so `npm run build` has to have happened first.
# Every HTML file in it: the shell and each page the build prerenders
# (`frontend/scripts/prerender.mjs`).
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DIST="$ROOT/frontend/dist"

if [ ! -f "$DIST/index.html" ]; then
    echo "no $DIST/index.html, run 'npm --prefix frontend run build' first" >&2
    exit 2
fi

status=0

for HTML in "$DIST"/*.html; do
    # One line, because a tag and its content can be on different lines and
    # grep works a line at a time. Structured data for search engines
    # (`application/ld+json`) is removed first: it is data a browser never
    # runs, so the policy does not apply to it. The build escapes every `<`
    # inside it, which is what makes `[^<]*` the whole block.
    flat=$(tr '\n' ' ' < "$HTML" | sed -E 's#<script type="application/ld\+json">[^<]*</script>##g')

    # A <script> with anything between the tags, as opposed to one that only
    # carries a src.
    if printf '%s' "$flat" | grep -qE '<script[^>]*>[[:space:]]*[^[:space:]<]'; then
        echo "inline <script> in $(basename "$HTML"), 'script-src self' will block it" >&2
        status=1
    fi

    if printf '%s' "$flat" | grep -qE '<style[^>]*>[[:space:]]*[^[:space:]<]'; then
        echo "inline <style> in $(basename "$HTML")" >&2
        status=1
    fi
done

if [ "$status" -eq 0 ]; then
    echo "No inline script or style in the built HTML, the policy's premise holds."
fi
exit "$status"
