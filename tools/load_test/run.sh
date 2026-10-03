#!/usr/bin/env bash
# From your Mac: run one test against the load-test VM and keep its results.
#   tools/load_test/run.sh screening https://<ip>.sslip.io HRS=10 CVS_PER_HR=100
#   tools/load_test/run.sh browse    https://<ip>.sslip.io ACCOUNTS=50 STEPS=25,50,100,200
set -euo pipefail
cd "$(dirname "$0")"
test_name="$1"; base="$2"; shift 2

case "$base" in *hrmitra.online*) echo "refusing: that is production" >&2; exit 1 ;; esac

results="results/$(date +%Y-%m-%d_%H%M)-$test_name"
mkdir -p "$results"
find ../../testdata -path '*resumes*' -name '*.pdf' | sort > "$results/cvs.txt"

env_args=()
for pair in "$@"; do env_args+=(-e "$pair"); done
k6 run --out csv="$results/metrics.csv.gz" -e BASE_URL="$base" -e CV_LIST="$PWD/$results/cvs.txt" -e OUT="$results/summary" \
    "${env_args[@]}" "$test_name.js" 2>&1 | tee "$results/k6.log"
echo "Results in tools/load_test/$results"
