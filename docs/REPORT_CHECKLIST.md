# Report checklist

## Required sections (from the brief) and where the material comes from

| # | Section | Material |
|---|---|---|
| 1 | Application description and architecture | README section 1 diagram + table; explain what each service does and how they call each other |
| 2 | Cloud infrastructure and tools | EC2 type/AMI/storage, security group, tool versions (`docker --version`, `minikube version`, `helm version`, Jenkins version) |
| 3 | Implementation steps with screenshots | Follow README phases; one screenshot per step |
| 4 | Jenkins pipeline script + stage explanation | `Jenkinsfile` + table in README section 7 |
| 5 | Dockerfiles | `services/*/Dockerfile` (explain base image, non-root user, gunicorn) |
| 6 | Kubernetes YAML | `k8s/*.yaml` (Deployment, Service, PV, PVC, HPA) |
| 7 | Prometheus config + Grafana screenshots | `monitoring/values.yaml`, `servicemonitor.yaml`, dashboard screenshots |
| 8 | Experimental results | Tables below, filled from your own runs |
| 9 | Problems, fixes, impact | Your real errors (keep a notes file while working) |
| 10 | Links | GitHub repo URL, DockerHub image URLs |

## Screenshot checklist (tick as you go)

- [ ] EC2 instance details + security group rules
- [ ] `docker --version`, `kubectl version --client`, `minikube version`, `helm version`
- [ ] Jenkins plugins installed; `dockerhub-creds` credential (secret hidden)
- [ ] GitHub repo, webhook with green tick in *Recent Deliveries*
- [ ] Build started automatically by a push (Jenkins "Started by GitHub push")
- [ ] Stage view with all stages green
- [ ] Console log of stage 1 (repository, branch, commit, checkout status)
- [ ] Console log of stage 2 (build) and a deliberately broken build stopping the pipeline (e.g. add a syntax error, then revert)
- [ ] JUnit unit-test result page; functional-test result page
- [ ] Failure screenshot artifact (run with `FORCE_FAIL=1` once, or break a test, then revert)
- [ ] DockerHub repositories with the three images and tags
- [ ] `kubectl -n shop get deploy,pods,svc,pvc,hpa` and `kubectl get pv`
- [ ] Application in the browser/curl output
- [ ] HPA scaling (`kubectl get hpa -w` with replicas rising)
- [ ] Fault tolerance (pod deleted, replacement created, probe summary)
- [ ] Rolling update (`rollout status`, `rollout history`, probe summary)
- [ ] Prometheus *Targets* page, Grafana data source, dashboards during experiments A and B
- [ ] Cleanup stage log, then `kubectl get all -A` / `docker ps -a` / `docker images` showing resources removed

## Result tables (fill with your numbers from `results/*_stats.csv`)

**Experiment A (1 replica, no HPA) vs B (HPA 1-5 replicas)** - same Locust profile

| Metric | Normal load (A) | Peak load (A) | Normal load (B) | Peak load (B) |
|---|---|---|---|---|
| Users | 5 | 60 | 5 | 60 |
| Requests/s | | | | |
| Median response time (ms) | | | | |
| 95th percentile (ms) | | | | |
| Failures (%) | | | | |
| product-service CPU (cores) | | | | |
| product-service replicas | 1 | 1 | | |

**HPA timeline (B):** time, CPU %, replicas -> from `results/hpa-enabled-k8s.log`.

**Fault tolerance:** time pod deleted, time replacement Ready, failed requests during the test.
**Rolling update:** old version, new version, duration, failed requests during the update.

## Analysis ideas (section 9)

- Why one worker + threads in gunicorn (metrics consistency, GIL) and what that means for CPU per pod.
- Why the HPA needs CPU `requests`, and why 50% of 100m triggers scaling early.
- Why `maxUnavailable: 0` + readiness probes avoid downtime.
- Bottlenecks you observed (CPU limit throttling, single PostgreSQL instance, Minikube host size) and what you would change.
