#!/bin/sh
# CS-13 style memory log: host used/available MiB, CmaFree kB, agent VmRSS kB, every 0.3 s.
# Usage: mem-sample.sh OUT SECONDS
pid=$(pgrep -f "^python3 -m agent serve" | head -n 1)
end=$(( $(date +%s) + $2 ))
while [ "$(date +%s)" -lt "$end" ]; do
  set -- "$1" "$2"
  echo "$(date +%s.%N) used=$(free -m | awk "/^Mem:/{print \$3}") avail=$(free -m | awk "/^Mem:/{print \$7}") cmafree=$(awk "/^CmaFree/{print \$2}" /proc/meminfo) rss=$(awk "/^VmRSS/{print \$2}" /proc/$pid/status)" >> "$1"
  sleep 0.3
done
