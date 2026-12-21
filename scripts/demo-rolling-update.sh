#!/usr/bin/env bash
# usage: DOCKERHUB_USER=<you> demo-rolling-update.sh <new-image-tag>
# Updates the frontend image while probing the app; shows no downtime.
set -e
TAG=${1:?usage: DOCKERHUB_USER=<you> $0 <new-image-tag>}
USER_NAME=${DOCKERHUB_USER:?set DOCKERHUB_USER}
URL="http://$(minikube ip):30080/health"
echo "== Current version =="; curl -s "$URL"; echo
"$(dirname "$0")/availability-probe.sh" "$URL" 90 > /tmp/probe-rollout.log &
PROBE=$!
sleep 3
kubectl -n shop set image deployment/frontend frontend="$USER_NAME/shop-frontend:$TAG"
kubectl -n shop rollout status deployment/frontend
echo "== New version =="; curl -s "$URL"; echo
kubectl -n shop rollout history deployment/frontend
wait $PROBE
echo "== Availability during rollout =="; tail -n 5 /tmp/probe-rollout.log
