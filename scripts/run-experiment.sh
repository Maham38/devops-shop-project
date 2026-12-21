#!/usr/bin/env bash
# usage: run-experiment.sh <name>      (needs: pip install locust)
# Runs the gradual Locust profile against the app and records HPA / pod state next to the results.
set -e
NAME=${1:?usage: $0 <name>   e.g. baseline-no-hpa or hpa-enabled}
cd "$(dirname "$0")/.."
mkdir -p results
HOST="http://$(minikube ip):30080"
( while true; do date +%T; kubectl -n shop get hpa,deploy,pods -o wide; echo; sleep 15; done ) > "results/$NAME-k8s.log" 2>&1 &
WATCH=$!
trap 'kill $WATCH 2>/dev/null || true' EXIT
locust -f loadtest/locustfile.py --headless --host "$HOST" --csv "results/$NAME" --html "results/$NAME.html"
echo "Results saved in results/$NAME*"
