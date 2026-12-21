import pytest
import requests

import app as frontend_app


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


PRODUCTS = [{"id": 1, "name": "Laptop", "price": 10.0, "stock": 5}]


@pytest.fixture
def client(monkeypatch):
    def fake_get(url, **kwargs):
        if url.endswith("/products"):
            return FakeResponse(200, PRODUCTS)
        if url.endswith("/orders"):
            return FakeResponse(200, [])
        return FakeResponse(200, {"iterations": 10, "result": 1})

    monkeypatch.setattr(frontend_app.requests, "get", fake_get)
    app = frontend_app.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    assert client.get("/health").get_json()["status"] == "ok"


def test_home_page_shows_products(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Laptop" in r.data
    assert b'id="place-order"' in r.data


def test_order_success_redirects_with_message(client, monkeypatch):
    order = {"quantity": 2, "product_name": "Laptop", "total": 20.0}
    monkeypatch.setattr(frontend_app.requests, "post", lambda *a, **k: FakeResponse(201, order))
    r = client.post("/order", data={"product_id": "1", "quantity": "2"}, follow_redirects=True)
    assert b"Order placed" in r.data


def test_order_failure_shows_reason(client, monkeypatch):
    monkeypatch.setattr(
        frontend_app.requests, "post", lambda *a, **k: FakeResponse(409, {"error": "Insufficient stock"})
    )
    r = client.post("/order", data={"product_id": "1", "quantity": "999"}, follow_redirects=True)
    assert b"Insufficient stock" in r.data


def test_order_invalid_form(client):
    r = client.post("/order", data={"product_id": "x"}, follow_redirects=True)
    assert b"Invalid form data" in r.data


def test_stress_forwards_to_product_service(client):
    assert client.get("/stress?n=10").status_code == 200
