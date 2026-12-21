"""Frontend: web UI that talks to the product and order services."""
import os

import requests
from flask import Flask, jsonify, redirect, render_template, request, url_for
from prometheus_client import CollectorRegistry
from prometheus_flask_exporter import PrometheusMetrics


def create_app():
    app = Flask(__name__)
    app.config["PRODUCT_SERVICE_URL"] = os.environ.get("PRODUCT_SERVICE_URL", "http://localhost:5001")
    app.config["ORDER_SERVICE_URL"] = os.environ.get("ORDER_SERVICE_URL", "http://localhost:5002")
    app.config["APP_VERSION"] = os.environ.get("APP_VERSION", "dev")
    PrometheusMetrics(app, registry=CollectorRegistry(), group_by="endpoint")

    def fetch(url):
        r = requests.get(url, timeout=3)
        r.raise_for_status()
        return r.json()

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="frontend", version=app.config["APP_VERSION"])

    @app.get("/")
    def index():
        msg = request.args.get("msg")
        level = request.args.get("level", "ok")
        products, orders = [], []
        try:
            products = fetch(f"{app.config['PRODUCT_SERVICE_URL']}/products")
        except requests.RequestException:
            msg, level = "Product service is unavailable", "error"
        try:
            orders = fetch(f"{app.config['ORDER_SERVICE_URL']}/orders")
        except requests.RequestException:
            if not msg:
                msg, level = "Order service is unavailable", "error"
        return render_template(
            "index.html", products=products, orders=orders, msg=msg, level=level,
            version=app.config["APP_VERSION"],
        )

    @app.post("/order")
    def place_order():
        try:
            payload = {
                "product_id": int(request.form["product_id"]),
                "quantity": int(request.form["quantity"]),
            }
        except (KeyError, ValueError):
            return redirect(url_for("index", msg="Invalid form data", level="error"))
        try:
            r = requests.post(f"{app.config['ORDER_SERVICE_URL']}/orders", json=payload, timeout=5)
        except requests.RequestException:
            return redirect(url_for("index", msg="Order service is unavailable", level="error"))
        if r.status_code == 201:
            o = r.json()
            msg = f"Order placed: {o['quantity']} x {o['product_name']} (total ${o['total']:.2f})"
            return redirect(url_for("index", msg=msg, level="ok"))
        try:
            reason = r.json().get("error", "unknown error")
        except ValueError:
            reason = "unknown error"
        return redirect(url_for("index", msg=f"Order failed: {reason}", level="error"))

    @app.get("/stress")
    def stress():
        """Forwards a CPU-heavy request to the product service (used by the load test)."""
        n = request.args.get("n", "200000")
        try:
            r = requests.get(f"{app.config['PRODUCT_SERVICE_URL']}/work", params={"n": n}, timeout=10)
            return jsonify(r.json()), r.status_code
        except requests.RequestException:
            return jsonify(error="Product service unavailable"), 503

    return app
