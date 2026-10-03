#!/usr/bin/env bash
# On the load-test VM while a test runs: every 5 seconds, each container's CPU
# and memory, and the VM's own, as CSV lines on stdout. Ctrl+C to stop.
#   tools/load_test/watch.sh > stats.csv
set -euo pipefail
echo "time,name,cpu_percent,mem_used,mem_limit,mem_percent"
while true; do
    now="$(date -u +%H:%M:%S)"
    docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}}' \
        | sed -e 's# / #,#' -e "s#^#$now,#"
    # The VM: load average, memory and swap in MiB.
    read -r load _ < /proc/loadavg
    free -m | awk -v t="$now" -v l="$load" \
        '/^Mem:/ {m=$3"/"$2} /^Swap:/ {s=$3"/"$2} END {print t",vm,load "l",mem "m",swap "s","}'
    sleep 5
done
