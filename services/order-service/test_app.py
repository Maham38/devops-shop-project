import pytest
import requests

import app as order_app


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


PRODUCT = {"id": 1, "name": "Laptop", "price": 100.0, "stock": 10}


@pytest.fixture
def client():
    app = order_app.create_app("sqlite://", "http://product-service")
    app.config["TESTING"] = True
    return app.test_client()


def mock_product_service(monkeypatch, get=None, post=None):
    monkeypatch.setattr(order_app.requests, "get", get or (lambda *a, **k: FakeResponse(200, PRODUCT)))
    monkeypatch.setattr(order_app.requests, "post", post or (lambda *a, **k: FakeResponse(200, PRODUCT)))


def test_health(client):
    assert client.get("/health").get_json()["status"] == "ok"


def test_create_order_success(client, monkeypatch):
    mock_product_service(monkeypatch)
    r = client.post("/orders", json={"product_id": 1, "quantity": 3})
    assert r.status_code == 201
    body = r.get_json()
    assert body["total"] == 300.0
    assert body["product_name"] == "Laptop"
    assert len(client.get("/orders").get_json()) == 1


def test_create_order_insufficient_stock(client, monkeypatch):
    mock_product_service(monkeypatch, post=lambda *a, **k: FakeResponse(409, {"error": "x"}))
    r = client.post("/orders", json={"product_id": 1, "quantity": 999})
    assert r.status_code == 409
    assert client.get("/orders").get_json() == []


def test_create_order_unknown_product(client, monkeypatch):
    mock_product_service(monkeypatch, get=lambda *a, **k: FakeResponse(404))
    assert client.post("/orders", json={"product_id": 5, "quantity": 1}).status_code == 404


def test_create_order_product_service_down(client, monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("down")

    mock_product_service(monkeypatch, get=boom)
    assert client.post("/orders", json={"product_id": 1, "quantity": 1}).status_code == 503


def test_create_order_validation(client):
    assert client.post("/orders", json={}).status_code == 400
    assert client.post("/orders", json={"product_id": 1, "quantity": 0}).status_code == 400
    assert client.post("/orders", json={"product_id": "a", "quantity": 1}).status_code == 400
