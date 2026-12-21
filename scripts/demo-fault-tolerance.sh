#!/usr/bin/env bash
# Kills one frontend pod while probing the application; Kubernetes must recreate it.
set -e
URL="http://$(minikube ip):30080/health"
echo "== Pods before =="; kubectl -n shop get pods -l app=frontend
"$(dirname "$0")/availability-probe.sh" "$URL" 45 > /tmp/probe-fault.log &
PROBE=$!
sleep 5
POD=$(kubectl -n shop get pod -l app=frontend -o jsonpath='{.items[0].metadata.name}')
echo "== Simulating failure: deleting pod $POD =="
kubectl -n shop delete pod "$POD" --wait=false
for i in 1 2 3 4 5 6; do sleep 4; echo "-- t+$((i*4))s"; kubectl -n shop get pods -l app=frontend; done
wait $PROBE
echo "== Availability during failure =="; tail -n 5 /tmp/probe-fault.log
