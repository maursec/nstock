"""Real login tests (no mocked users). Needs the seed loaded:
demo users maria@nstock.test (owner) and devon@nstock.test (staff),
password "nstock-demo"."""
import pytest
from fastapi.testclient import TestClient

from backend.main import app

DEMO_PASSWORD = "nstock-demo"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-" * 3)
    # test_main.py replaces login with a fake owner; undo that here
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    yield TestClient(app)
    app.dependency_overrides.update(saved)


def login(client, email, password=DEMO_PASSWORD):
    return client.post("/login", json={"email": email, "password": password})


def test_owner_can_log_in(client):
    response = login(client, "maria@nstock.test")
    assert response.status_code == 200
    assert response.json()["role"] == "owner"
    assert response.json()["access_token"]


def test_wrong_password_rejected(client):
    assert login(client, "maria@nstock.test", "wrong").status_code == 401


def test_token_unlocks_products(client):
    assert client.get("/products").status_code == 401

    token = login(client, "maria@nstock.test").json()["access_token"]
    response = client.get("/products", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert len(response.json()) > 0


def test_staff_cannot_add_products(client):
    token = login(client, "devon@nstock.test").json()["access_token"]
    response = client.post(
        "/products",
        json={"name": "Staff Test", "quantity": 1},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403


def test_staff_can_record_stock(client):
    token = login(client, "devon@nstock.test").json()["access_token"]
    response = client.post(
        "/stock-transactions",
        json={"product_id": 1, "quantity": 1, "transaction_type": "IN"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
