"""Gradual load profile: normal -> increased -> peak -> cool-down.

Run (headless):
  locust -f loadtest/locustfile.py --headless --host http://$(minikube ip):30080 \
         --csv results/run1 --html results/run1.html
"""
from locust import HttpUser, LoadTestShape, between, task


class ShopUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(3)
    def home(self):
        self.client.get("/")

    @task(5)
    def cpu_heavy(self):
        # frontend -> product-service /work  (this is what makes CPU rise)
        self.client.get("/stress?n=200000", name="/stress")

    @task(1)
    def order(self):
        self.client.post("/order", data={"product_id": 2, "quantity": 1}, name="/order")


class GradualShape(LoadTestShape):
    # (end_time_seconds, users, spawn_rate)
    stages = [
        (120, 5, 1),     # 0-2 min   : normal load
        (300, 30, 5),    # 2-5 min   : increased load
        (480, 60, 5),    # 5-8 min   : peak load
        (600, 5, 5),     # 8-10 min  : cool-down
    ]

    def tick(self):
        run_time = self.get_run_time()
        for end, users, rate in self.stages:
            if run_time < end:
                return users, rate
        return None
