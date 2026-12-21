#!/usr/bin/env bash
# Sends one request every 0.5 s and counts HTTP status codes.
# usage: availability-probe.sh <url> [seconds]
URL=${1:?usage: $0 <url> [seconds]}
DURATION=${2:-60}
end=$((SECONDS + DURATION)); ok=0; fail=0
while [ "$SECONDS" -lt "$end" ]; do
  code=$(curl -s -o /dev/null -m 2 -w '%{http_code}' "$URL" || true)
  if [ "$code" = "200" ]; then ok=$((ok + 1)); else fail=$((fail + 1)); echo "$(date +%T) non-200 response: $code"; fi
  sleep 0.5
done
echo "Probe finished: $ok successful, $fail failed requests"
