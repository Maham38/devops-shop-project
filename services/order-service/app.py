"""Order service: creates orders; calls the product service to reserve stock."""
import os
import time
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from prometheus_client import CollectorRegistry
from prometheus_flask_exporter import PrometheusMetrics

db = SQLAlchemy()


def _now():
    return datetime.now(timezone.utc)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, nullable=False)
    product_name = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=_now)

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "quantity": self.quantity,
            "total": round(self.total, 2),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def init_db(app, retries=30, delay=2):
    with app.app_context():
        for _ in range(retries):
            try:
                db.create_all()
                return
            except Exception:
                db.session.rollback()
                time.sleep(delay)
        raise RuntimeError("Database not reachable")


def create_app(database_url=None, product_service_url=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url or os.environ.get(
        "DATABASE_URL", "sqlite:///order.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["PRODUCT_SERVICE_URL"] = product_service_url or os.environ.get(
        "PRODUCT_SERVICE_URL", "http://localhost:5001"
    )
    db.init_app(app)
    PrometheusMetrics(app, registry=CollectorRegistry(), group_by="endpoint")
    init_db(app)

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="order-service")

    @app.get("/orders")
    def list_orders():
        orders = Order.query.order_by(Order.id.desc()).limit(10).all()
        return jsonify([o.to_dict() for o in orders])

    @app.post("/orders")
    def create_order():
        data = request.get_json(silent=True) or {}
        try:
            product_id = int(data["product_id"])
            quantity = int(data["quantity"])
        except (KeyError, TypeError, ValueError):
            return jsonify(error="product_id and quantity must be integers"), 400
        if quantity <= 0:
            return jsonify(error="quantity must be greater than zero"), 400

        base = app.config["PRODUCT_SERVICE_URL"]
        try:
            pr = requests.get(f"{base}/products/{product_id}", timeout=3)
            if pr.status_code == 404:
                return jsonify(error="Product not found"), 404
            pr.raise_for_status()
            product = pr.json()
            rr = requests.post(
                f"{base}/products/{product_id}/reserve", json={"quantity": quantity}, timeout=3
            )
            if rr.status_code == 409:
                return jsonify(error="Insufficient stock"), 409
            rr.raise_for_status()
        except requests.RequestException:
            return jsonify(error="Product service unavailable"), 503

        order = Order(
            product_id=product_id,
            product_name=product["name"],
            quantity=quantity,
            total=product["price"] * quantity,
        )
        db.session.add(order)
        db.session.commit()
        return jsonify(order.to_dict()), 201

    return app
