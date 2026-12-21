# CSC418 Lab Project - Automated, Scalable and Resilient Microservices Deployment

Jenkins -> Docker -> Kubernetes (Minikube) -> Prometheus + Grafana, on one AWS EC2 instance.

## 1. What this project is

A small shop made of **three microservices and one database**:

```
 Browser / Locust
        |  :30080 (NodePort)
   +----v-----+     HTTP      +-----------------+
   | frontend |-------------->| product-service |---+
   +----+-----+               +--------^--------+   |   +------------+
        |  HTTP                        | reserve    +-->| PostgreSQL |  (PV + PVC)
        |                     +--------+--------+   |   |  productdb |
        +-------------------->|  order-service  |---+   |  orderdb   |
                              +-----------------+       +------------+
   every service exposes /metrics  ->  Prometheus  ->  Grafana
```

| Service | Job | Talks to |
|---|---|---|
| `frontend` | Web page (list products, place order) | product-service, order-service |
| `product-service` | Product list, stock reservation, `/work` (CPU burner for the HPA demo) | PostgreSQL `productdb` |
| `order-service` | Creates orders, asks product-service to reserve stock | product-service, PostgreSQL `orderdb` |

### Repository layout

| Path | Purpose | Rubric stage |
|---|---|---|
| `services/*` | Source code, unit tests (`test_app.py`), `Dockerfile`, requirements | 2, 3, 4 |
| `tests/` | Selenium functional tests + failure screenshots | 5 |
| `docker-compose.yml` | Starts the app + a Selenium Chrome container for the functional tests | 5 |
| `Jenkinsfile` | The complete 8-stage pipeline | 1-8 |
| `k8s/` | Namespace, PostgreSQL (PV/PVC), 3 Deployments, Services, HPA | 6 |
| `monitoring/` | Helm values, ServiceMonitor, Grafana dashboard | 7 |
| `loadtest/locustfile.py` | Gradual load profile (5 -> 30 -> 60 users) | 6b, 7c |
| `scripts/` | Fault-tolerance, rolling-update and experiment scripts | 6c, 6d, 7c |
| `docs/REPORT_CHECKLIST.md` | Report outline, screenshot list, result tables | Report |

> **Be honest in the report:** this is a ready-made sample application (allowed by the brief). Use *your own* GitHub
> repo, DockerHub account and EC2 instance, run everything yourself, and take your own screenshots and measurements.
> Read each file once so you can explain it in a viva.

---

## 2. Phase 1 - AWS EC2 instance (about 15 min)

| Setting | Value |
|---|---|
| AMI | Ubuntu Server 24.04 LTS (22.04 also works) |
| Instance type | **t3.xlarge** (4 vCPU, 16 GB) comfortable; t3.large (2 vCPU, 8 GB) is the minimum and will be slow |
| Storage | 40 GB gp3 |
| Security group | 22 (SSH) from *your IP*; 8080 (Jenkins) from your IP **and GitHub webhook ranges** (for a lab you may open 8080 to 0.0.0.0/0 - close it afterwards) |
| Elastic IP | Allocate and attach one, so the webhook URL does not change after a stop/start |

**Cost warning:** *stop* the instance when you are not working (you pay for storage only), and delete it after submission.

```bash
ssh -i your-key.pem ubuntu@<ELASTIC-IP>
```

## 3. Phase 2 - Install the tools (about 20 min)

```bash
sudo apt-get update && sudo apt-get install -y git curl wget unzip fontconfig openjdk-17-jre
```

**Docker (includes the `docker compose` plugin)**
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
```

**Jenkins** - the repository signing key changes from time to time, so copy the *current* Debian/Ubuntu commands
from <https://www.jenkins.io/doc/book/installing/linux/>. They look like this:
```bash
sudo wget -O /etc/apt/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key   # use the key name shown on that page
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" | sudo tee /etc/apt/sources.list.d/jenkins.list
sudo apt-get update && sudo apt-get install -y jenkins
sudo usermod -aG docker jenkins          # Jenkins must be able to run docker
sudo systemctl restart jenkins
```

**kubectl, Minikube, Helm** (installed in `/usr/local/bin` so the Jenkins service can find them - avoid snap versions)
```bash
curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -m 0755 kubectl /usr/local/bin/kubectl

curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
sudo install minikube-linux-amd64 /usr/local/bin/minikube

curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
```

**Start Minikube as the `jenkins` user** (so the pipeline and you share one cluster)
```bash
sudo -iu jenkins                 # if this fails: sudo -u jenkins -H bash -l
minikube start --driver=docker --cpus=3 --memory=6144     # t3.large: --cpus=2 --memory=4096
minikube addons enable metrics-server                    # required by the HPA
kubectl get nodes                                         # STATUS must be Ready
exit
```
> **From now on, run every `kubectl`, `minikube` and `helm` command inside `sudo -iu jenkins`.**

## 4. Phase 3 - Test the app locally first (10 min)

Always prove the application works *before* debugging Jenkins.

```bash
git clone <your repo>   # or unzip this project, then: cd shop-devops
docker compose -f docker-compose.yml -f docker-compose.local.yml up --build -d
curl http://localhost:5001/health          # {"service":"frontend","status":"ok",...}
docker compose -f docker-compose.yml -f docker-compose.local.yml down -v
```
(Without a browser on EC2 you can only use `curl`; that is enough.)

## 5. Phase 4 - GitHub and DockerHub

1. Create a **public** GitHub repository, e.g. `devops-shop-project`.
2. Edit `Jenkinsfile`: set `DOCKERHUB_USER = 'your-dockerhub-username'`.
3. Push:
```bash
git init && git add . && git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<you>/devops-shop-project.git
git push -u origin main
```
4. DockerHub: create an account, then *Account Settings -> Personal access tokens* -> create a token (Read & Write). Use the token as the password in Jenkins.

## 6. Phase 5 - Configure Jenkins (20 min)

1. Open `http://<ELASTIC-IP>:8080`. Get the unlock password: `sudo cat /var/lib/jenkins/secrets/initialAdminPassword`. Install **suggested plugins**, create the admin user.
2. *Manage Jenkins -> Plugins -> Available*: make sure these are installed: **Git, GitHub, Pipeline, Docker Pipeline, Credentials Binding, JUnit, Timestamper**. Restart if asked.
3. *Manage Jenkins -> Credentials -> Global -> Add*: kind **Username with password**, username = DockerHub username, password = the token, **ID = `dockerhub-creds`** (must match the Jenkinsfile).
4. *New Item* -> name `shop-pipeline` -> **Pipeline** -> OK.
   - *Build Triggers*: tick **GitHub hook trigger for GITScm polling**.
   - *Pipeline*: Definition **Pipeline script from SCM**, SCM **Git**, Repository URL = your repo, Branch `*/main`, Script Path `Jenkinsfile`.
   - Save.
5. **Webhook:** GitHub repo -> *Settings -> Webhooks -> Add webhook*:
   Payload URL `http://<ELASTIC-IP>:8080/github-webhook/` (keep the trailing slash), Content type `application/json`, event **Just the push event**. A green tick should appear under *Recent Deliveries*.

## 7. Phase 6 - Run the pipeline

First run: *Build with Parameters*, **untick `RUN_CLEANUP`** (you still need the cluster for the demos). The first run takes 15-25 minutes (image pulls, Helm).

| Stage | What happens | Fails the pipeline when |
|---|---|---|
| 1 Code Fetch | `checkout scm`; prints repo URL, branch, commit, checkout status | repo unreachable |
| 2 Code Build | `python:3.11-slim` container is the build agent; installs dependencies of each service | a dependency or syntax error |
| 3 Unit Tests | pytest for every service; JUnit report published | any test fails |
| 4 Docker Images | builds, tags (`<build-number>` and `latest`), pushes to DockerHub | build or login/push error |
| 5 Functional Tests | Compose starts app + Selenium Chrome; Selenium tests run; JUnit report + failure screenshots archived | any test fails |
| 6 Kubernetes Deployment | applies `k8s/`, waits for rollouts, checks the app through the NodePort | rollout timeout, app not reachable |
| 7 Prometheus & Grafana | Helm installs kube-prometheus-stack, applies ServiceMonitor + dashboard | Helm timeout |
| 8 Cleanup | waits N minutes, removes containers, images, K8s resources, monitoring | - |

Test the webhook: change something small (e.g. a heading in `index.html`), `git push`, and watch a build start by itself.

## 8. Phase 7 - Demonstrations (run inside `sudo -iu jenkins`)

Get the project onto the server: `git clone https://github.com/<you>/devops-shop-project.git && cd devops-shop-project`.

### 8.1 Verify the deployment (6a)
```bash
kubectl -n shop get deploy,pods,svc,pvc,hpa
kubectl get pv
curl http://$(minikube ip):30080/health
```

### 8.2 Autoscaling with load (6b) and before/after comparison (7c)
```bash
sudo apt-get install -y python3-venv && python3 -m venv ~/lv && ~/lv/bin/pip install locust && export PATH=~/lv/bin:$PATH

# Experiment A - baseline: one replica, no autoscaler
kubectl -n shop delete hpa product-service --ignore-not-found
kubectl -n shop scale deployment product-service --replicas=1
scripts/run-experiment.sh baseline-no-hpa        # 10 minutes

# Experiment B - autoscaling enabled
kubectl apply -f k8s/50-hpa.yaml
sleep 120                                        # let the system settle
scripts/run-experiment.sh hpa-enabled            # 10 minutes
```
Second terminal during B: `kubectl -n shop get hpa -w` and watch the replicas grow from 1 to up to 5. Keep Grafana open at the same time (section 9).
Each run produces `results/<name>_stats.csv` (average / p95 response time, requests per second, failures), an HTML report and a Kubernetes log. Put the two runs side by side in your report.

### 8.3 Fault tolerance (6c)
```bash
scripts/demo-fault-tolerance.sh
```
It deletes one frontend pod and shows the replacement pod appearing while the probe confirms the app stays available (the second frontend replica keeps serving).

### 8.4 Rolling update (6d)
Trigger build #2 (push a visible change such as new heading text; do **not** change `RUN_CLEANUP` to true yet). While it is deploying, run in another terminal:
```bash
scripts/availability-probe.sh http://$(minikube ip):30080/health 120
```
Or switch between two existing versions directly:
```bash
DOCKERHUB_USER=<you> scripts/demo-rolling-update.sh 1      # moves frontend to the image of build #1 (or any pushed tag)
kubectl -n shop rollout history deployment/frontend
```
`maxUnavailable: 0` + readiness probes are why there is no downtime.

## 9. Phase 8 - Monitoring (Prometheus and Grafana)

Minikube's IP is private to the EC2 machine, so reach the UIs through an SSH tunnel from your laptop:

```bash
# on EC2 (as jenkins): minikube ip     -> e.g. 192.168.49.2
# on your laptop:
ssh -i your-key.pem -L 3000:192.168.49.2:32000 -L 9090:192.168.49.2:32090 ubuntu@<ELASTIC-IP>
```
Then open <http://localhost:3000> (user `admin`, password `admin123`) and <http://localhost:9090>.

| Requirement | Where to show it |
|---|---|
| Prometheus + Grafana deployed | `kubectl -n monitoring get pods` |
| Prometheus collects K8s + app metrics | Prometheus -> *Status -> Targets* (`shop-services` ServiceMonitor, all UP) |
| Prometheus is a Grafana data source | Grafana -> *Connections -> Data sources* (created by the chart) |
| Dashboards | Grafana -> *Dashboards* -> **Shop Microservices - Performance** (or import `monitoring/grafana-dashboard.json`) |
| CPU / memory per pod, replicas, restarts, availability | panels 1-6 |
| Response time and throughput | panels 7-8 (from `flask_http_request_*` metrics) |

Take dashboard screenshots **during** experiments A and B.

## 10. Phase 9 - Cleanup

When *all* screenshots are done: *Build with Parameters* with `RUN_CLEANUP` ticked and `CLEANUP_DELAY_MINUTES` = 2 (a short delay is fine for this run), **or** run the commands from stage 8 manually. Then stop the EC2 instance.
Postgres data stays on the node in `/data/shop-postgres` (PV reclaim policy `Retain`); `minikube delete` removes it.

---

## 11. Common problems

| Symptom | Cause | Fix |
|---|---|---|
| `permission denied ... docker.sock` in Jenkins | `jenkins` not in `docker` group, or Jenkins not restarted | `sudo usermod -aG docker jenkins && sudo systemctl restart jenkins` |
| `kubectl: command not found` / `minikube: command not found` in a build | installed via snap (not in the service PATH) | install to `/usr/local/bin` as shown above |
| `The connection to the server localhost:8080 was refused` | you ran `kubectl` as `ubuntu`, cluster belongs to `jenkins` | `sudo -iu jenkins` first |
| Webhook shows red cross / 403 | port 8080 closed, wrong URL, or missing trailing slash | fix security group, URL `.../github-webhook/` |
| Build does not start on push | job trigger box not ticked | tick *GitHub hook trigger for GITScm polling* |
| `denied: requested access to the resource is denied` on push | wrong `DOCKERHUB_USER` or credential ID | must match exactly (`dockerhub-creds`) |
| Pods `ImagePullBackOff` | image name/tag typo, private repo, or push failed | check `kubectl -n shop describe pod`; make DockerHub repos public |
| `<unknown>/50%` in `kubectl get hpa` | metrics-server not ready | `minikube addons enable metrics-server`, wait 1-2 min; deployment needs CPU `requests` (already set) |
| HPA never scales | load too low | check Locust really ran (`/stress` requests); watch `kubectl top pods -n shop` |
| Pods `Pending` | not enough CPU/memory | bigger instance or `minikube start --memory ...` |
| Selenium test cannot connect | Selenium container still starting | the test waits up to 150 s; check `docker compose -p <project> logs` |
| Helm install times out | low memory / slow image pulls | wait, retry the stage; give Minikube more memory |
| Grafana panels show "No data" | ServiceMonitor not applied or scrape not yet run | Prometheus -> Targets; wait 1 min; generate some traffic |

## 12. Suggested 4-day plan (deadline looks like 25 Dec - check with your instructor)

| Day | Goal |
|---|---|
| 1 | EC2 + tools + Jenkins + repo + webhook; stages 1-4 green |
| 2 | Stages 5-6 green; take screenshots of every stage as you go |
| 3 | Monitoring, experiments A/B, fault tolerance, rolling update, cleanup |
| 4 | Write the report using `docs/REPORT_CHECKLIST.md` |
