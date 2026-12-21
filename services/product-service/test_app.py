import pytest

from app import create_app


@pytest.fixture
def client():
    app = create_app("sqlite://")  # in-memory DB, fresh for every test
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_seed_products_are_listed(client):
    r = client.get("/products")
    assert r.status_code == 200
    assert len(r.get_json()) == 3


def test_get_product_and_not_found(client):
    assert client.get("/products/1").status_code == 200
    assert client.get("/products/9999").status_code == 404


def test_create_product(client):
    r = client.post("/products", json={"name": "Mouse", "price": 15.5, "stock": 10})
    assert r.status_code == 201
    assert r.get_json()["name"] == "Mouse"


def test_create_duplicate_and_invalid(client):
    assert client.post("/products", json={"name": "Laptop", "price": 1}).status_code == 409
    assert client.post("/products", json={"price": 1}).status_code == 400
    assert client.post("/products", json={"name": "X", "price": -5}).status_code == 400


def test_reserve_reduces_stock(client):
    before = client.get("/products/2").get_json()["stock"]
    r = client.post("/products/2/reserve", json={"quantity": 3})
    assert r.status_code == 200
    assert r.get_json()["stock"] == before - 3


def test_reserve_insufficient_stock(client):
    r = client.post("/products/1/reserve", json={"quantity": 10**9})
    assert r.status_code == 409


def test_reserve_validation(client):
    assert client.post("/products/1/reserve", json={"quantity": 0}).status_code == 400
    assert client.post("/products/1/reserve", json={}).status_code == 400
    assert client.post("/products/999/reserve", json={"quantity": 1}).status_code == 404


def test_work_endpoint(client):
    r = client.get("/work?n=1000")
    assert r.status_code == 200
    assert r.get_json()["iterations"] == 1000


def test_metrics_endpoint(client):
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert b"flask_http_request" in r.data
