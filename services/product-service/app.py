"""Product service: product catalogue + stock reservation (PostgreSQL)."""
import os
import time

from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from prometheus_client import CollectorRegistry
from prometheus_flask_exporter import PrometheusMetrics

db = SQLAlchemy()

SEED = [("Laptop", 999.99, 100000), ("Headphones", 59.50, 50000), ("Keyboard", 24.99, 20000)]


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "price": self.price, "stock": self.stock}


def init_db(app, retries=30, delay=2):
    """Create tables and seed data. Retries because the DB pod may start later."""
    with app.app_context():
        for _ in range(retries):
            try:
                db.create_all()
                if Product.query.count() == 0:
                    for name, price, stock in SEED:
                        db.session.add(Product(name=name, price=price, stock=stock))
                    db.session.commit()
                return
            except Exception:  # DB not ready, or another replica seeded first
                db.session.rollback()
                time.sleep(delay)
        raise RuntimeError("Database not reachable")


def create_app(database_url=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url or os.environ.get(
        "DATABASE_URL", "sqlite:///product.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    PrometheusMetrics(app, registry=CollectorRegistry(), group_by="endpoint")
    init_db(app)

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="product-service")

    @app.get("/products")
    def list_products():
        return jsonify([p.to_dict() for p in Product.query.order_by(Product.id).all()])

    @app.get("/products/<int:pid>")
    def get_product(pid):
        product = db.session.get(Product, pid)
        if product is None:
            return jsonify(error="Product not found"), 404
        return jsonify(product.to_dict())

    @app.post("/products")
    def create_product():
        data = request.get_json(silent=True) or {}
        try:
            name = str(data["name"]).strip()
            price = float(data["price"])
            stock = int(data.get("stock", 0))
        except (KeyError, TypeError, ValueError):
            return jsonify(error="name, price (and optional stock) are required"), 400
        if not name or price < 0 or stock < 0:
            return jsonify(error="Invalid values"), 400
        if Product.query.filter_by(name=name).first():
            return jsonify(error="Product already exists"), 409
        product = Product(name=name, price=price, stock=stock)
        db.session.add(product)
        db.session.commit()
        return jsonify(product.to_dict()), 201

    @app.post("/products/<int:pid>/reserve")
    def reserve(pid):
        data = request.get_json(silent=True) or {}
        try:
            qty = int(data["quantity"])
        except (KeyError, TypeError, ValueError):
            return jsonify(error="quantity must be an integer"), 400
        if qty <= 0:
            return jsonify(error="quantity must be greater than zero"), 400
        product = db.session.get(Product, pid, with_for_update=True)  # row lock
        if product is None:
            db.session.rollback()
            return jsonify(error="Product not found"), 404
        if product.stock < qty:
            db.session.rollback()
            return jsonify(error="Insufficient stock"), 409
        product.stock -= qty
        db.session.commit()
        return jsonify(product.to_dict())

    @app.get("/work")
    def work():
        """CPU-bound endpoint used to trigger the Horizontal Pod Autoscaler."""
        try:
            n = min(int(request.args.get("n", 200000)), 2_000_000)
        except ValueError:
            return jsonify(error="n must be an integer"), 400
        total = 0
        for i in range(n):
            total += (i * i) % 7
        return jsonify(iterations=n, result=total)

    return app
