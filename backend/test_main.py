from fastapi.testclient import TestClient
from main import app
from backend.auth import get_current_user, require_owner

def mock_current_user():
    return {"sub": "1", "role": "owner"}

app.dependency_overrides[get_current_user] = mock_current_user
app.dependency_overrides[require_owner] = mock_current_user

client = TestClient(app)

def test_home():
    response = client.get("/")
    assert response.status_code == 200

def test_get_products():
    response = client.get("/products")
    assert response.status_code == 200

def test_get_suppliers():
    response = client.get("/suppliers")
    assert response.status_code == 200


def test_get_purchase_orders():
    response = client.get("/purchase-orders")
    assert response.status_code == 200

def test_get_purchase_order_by_id():
    response = client.get("/purchase-orders/1")
    assert response.status_code == 200


def test_add_stock_in():
    new_product = {
        "name": "Stock In Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.post(
        "/stock-transactions",
        json={
            "product_id": product_id,
            "quantity": 5,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 200
    assert response.json()["current_stock"] == 15


def test_add_stock_out():
    new_product = {
        "name": "Stock Out Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.post(
        "/stock-transactions",
        json={
            "product_id": product_id,
            "quantity": 5,
            "transaction_type": "OUT"
        }
    )

    assert response.status_code == 200
    assert response.json()["current_stock"] == 5


def test_invalid_quantity():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": -5,
            "transaction_type": "IN"
        }
    )
    assert response.status_code == 400


def test_invalid_transaction_type():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": 5,
            "transaction_type": "INVALID"
        }
    )
    assert response.status_code == 400


def test_product_not_found():
    response = client.get("/products/9999")
    assert response.status_code == 404


def test_supplier_not_found():
    response = client.get("/suppliers/9999")
    assert response.status_code == 404


def test_purchase_order_not_found():
    response = client.get("/purchase-orders/9999")
    assert response.status_code == 404


def test_insufficient_stock():
    new_product = {
        "name": "Insufficient Stock Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.post(
        "/stock-transactions",
        json={
            "product_id": product_id,
            "quantity": 999999,
            "transaction_type": "OUT"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Not enough stock"


def test_add_product():
    new_product = {
        "name": "Test Product",
        "price": 25.99,
        "quantity": 50
    }

    response = client.post(
        "/products",
        json=new_product
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Product added successfully"


def test_delete_product():
    response = client.get("/products")
    product_id = response.json()[0]["id"]

    response = client.delete(f"/products/{product_id}")

    assert response.status_code == 200
    assert response.json()["message"] == "Product deleted successfully"


def test_update_product():
    new_product = {
        "name": "Product for Update Test",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200

    product_id = response.json()["product"]["id"]

    updated_product = {
        "name": "Updated Product",
        "quantity": 50
    }

    response = client.put(
        f"/products/{product_id}",
        json=updated_product
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Product updated successfully"


def test_add_supplier():
    new_supplier = {
        "name": "Test Supplier",
        "email": "test@example.com",
        "phone": "1234567890"
    }

    response = client.post(
        "/suppliers",
        json=new_supplier
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Supplier added successfully"


def test_delete_supplier():
    new_supplier = {
        "name": "Supplier for Delete Test",
        "email": "delete@example.com",
        "phone": "1234567890"
    }

    response = client.post("/suppliers", json=new_supplier)
    assert response.status_code == 200

    supplier_id = response.json()["supplier"]["id"]

    response = client.delete(f"/suppliers/{supplier_id}")

    assert response.status_code == 200
    assert response.json()["message"] == "Supplier deleted successfully"


def test_update_supplier():
    response = client.get("/suppliers")
    supplier_id = response.json()[0]["id"]

    updated_supplier = {
        "name": "Updated Supplier",
        "email": "updated@example.com",
        "phone": "9876543210"
    }

    response = client.put(
        f"/suppliers/{supplier_id}",
        json=updated_supplier
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Supplier updated successfully"


def test_add_purchase_order():
    new_product = {
        "name": "Purchase Order Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    new_supplier = {
        "name": "Purchase Order Test Supplier",
        "email": "po@example.com",
        "phone": "1234567890"
    }

    response = client.post("/suppliers", json=new_supplier)
    assert response.status_code == 200
    supplier_id = response.json()["supplier"]["id"]

    new_order = {
        "product_id": product_id,
        "supplier_id": supplier_id,
        "quantity": 5
    }

    response = client.post(
        "/purchase-orders",
        json=new_order
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Purchase order added successfully"


def test_delete_purchase_order():
    new_product = {
        "name": "PO Delete Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    new_supplier = {
        "name": "PO Delete Test Supplier",
        "email": "podelete@example.com",
        "phone": "1234567890"
    }

    response = client.post("/suppliers", json=new_supplier)
    assert response.status_code == 200
    supplier_id = response.json()["supplier"]["id"]

    new_order = {
        "product_id": product_id,
        "supplier_id": supplier_id,
        "quantity": 5
    }

    response = client.post("/purchase-orders", json=new_order)
    assert response.status_code == 200

    order_id = response.json()["purchase_order"]["id"]

    response = client.delete(
        f"/purchase-orders/{order_id}"
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Purchase order deleted successfully"


def test_update_purchase_order():
    new_product = {
        "name": "PO Update Test Product",
        "quantity": 10
    }

    response = client.post("/products", json=new_product)
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    new_supplier = {
        "name": "PO Update Test Supplier",
        "email": "poupdate@example.com",
        "phone": "1234567890"
    }

    response = client.post("/suppliers", json=new_supplier)
    assert response.status_code == 200
    supplier_id = response.json()["supplier"]["id"]

    new_order = {
        "product_id": product_id,
        "supplier_id": supplier_id,
        "quantity": 5
    }

    response = client.post("/purchase-orders", json=new_order)
    assert response.status_code == 200
    order_id = response.json()["purchase_order"]["id"]

    updated_order = {
        "product_id": product_id,
        "supplier_id": supplier_id,
        "quantity": 20
    }

    response = client.put(
        f"/purchase-orders/{order_id}",
        json=updated_order
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Purchase order updated successfully"


def test_stock_product_not_found():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 999999,
            "quantity": 5,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


def test_zero_quantity():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": 0,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Quantity must be greater than zero"


def test_negative_quantity():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": -10,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Quantity must be greater than zero"


def test_lowercase_transaction_type():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": 5,
            "transaction_type": "in"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Transaction type must be IN or OUT"


def test_missing_quantity():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 422


def test_missing_product_id():
    response = client.post(
        "/stock-transactions",
        json={
            "quantity": 5,
            "transaction_type": "IN"
        }
    )

    assert response.status_code == 422


def test_missing_transaction_type():
    response = client.post(
        "/stock-transactions",
        json={
            "product_id": 1,
            "quantity": 5
        }
    )

    assert response.status_code == 422


def test_missing_product_name():
    response = client.post(
        "/products",
        json={
            "quantity": 10
        }
    )

    assert response.status_code == 422

def test_cors():
    response = client.get(
        "/products",
        headers={"Origin": "http://localhost:4200"}
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:4200"

def test_get_low_stock():
    response = client.get("/low-stock")

    assert response.status_code == 200
    assert isinstance(response.json(), list)

    for product in response.json():
        assert product["on_hand"] <= product["reorder_point"]


def test_get_reorder_recommendations():
    response = client.get("/reorder-recommendations")

    assert response.status_code == 200
    assert isinstance(response.json(), list)

    for product in response.json():
        assert product["recommended_quantity"] == max(
            0,
            2 * product["reorder_point"] - product["on_hand"]
        )


def test_negative_reorder_point():
    response = client.post(
        "/products",
        json={
            "name": "Reorder Test Product",
            "quantity": 10,
            "reorder_point": -5
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Reorder point cannot be negative"

def test_reorder_quantity_calculation():
    response = client.post(
        "/products",
        json={
            "name": "Low Stock Test Product",
            "quantity": 5,
            "reorder_point": 20
        }
    )

    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.get("/reorder-recommendations")
    assert response.status_code == 200

    product = next(
        p for p in response.json()
        if p["product_id"] == product_id
    )

    # Order up to 2 x reorder point: 2 * 20 - 5 = 35
    assert product["target_level"] == 40
    assert product["recommended_quantity"] == 35

def test_sufficient_stock():
    response = client.post(
        "/products",
        json={
            "name": "Sufficient Stock Test Product",
            "quantity": 50,
            "reorder_point": 20
        }
    )

    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.get("/low-stock")
    assert response.status_code == 200

    assert all(
        p["product_id"] != product_id
        for p in response.json()
    )

def test_get_slow_movers():
    response = client.post(
        "/products",
        json={
            "name": "Slow Moving Test Product",
            "quantity": 10
        }
    )

    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.get("/reports/slow-movers")

    assert response.status_code == 200
    assert isinstance(response.json(), list)

    product = next(
        p for p in response.json()
        if p["product_id"] == product_id
    )

    assert product["on_hand"] == 10
    assert product["sold_30d"] == 0

def test_get_inventory_turnover():
    response = client.post(
        "/products",
        json={
            "name": "Turnover Test Product",
            "quantity": 20
        }
    )

    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.get("/reports/turnover")

    assert response.status_code == 200
    assert isinstance(response.json(), list)

    product = next(
        p for p in response.json()
        if p["product_id"] == product_id
    )

    assert product["on_hand_now"] == 20
    assert product["sold_90d"] == 0
    assert product["turnover_90d"] == 0

def test_inventory_turnover_with_sales():
    response = client.post(
        "/products",
        json={
            "name": "Turnover Sales Test Product",
            "quantity": 20
        }
    )

    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    response = client.post(
        "/stock-transactions",
        json={
            "product_id": product_id,
            "quantity": 10,
            "transaction_type": "OUT"
        }
    )

    assert response.status_code == 200

    response = client.get("/reports/turnover")
    assert response.status_code == 200

    product = next(
        p for p in response.json()
        if p["product_id"] == product_id
    )

    assert product["on_hand_now"] == 10
    assert product["sold_90d"] == 10
    assert product["turnover_90d"] == 2

def test_export_slow_movers_csv():
    response = client.get("/reports/slow-movers/csv")

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "slow_movers.csv" in response.headers["content-disposition"]
    assert "product_id,sku,name,on_hand,sold_30d,last_sale" in response.text

def test_export_turnover_csv():
    response = client.get("/reports/turnover/csv")

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "turnover.csv" in response.headers["content-disposition"]
    assert "product_id,sku,name,sold_90d,on_hand_start,on_hand_now,turnover_90d" in response.text

def test_export_slow_movers_pdf():
    response = client.get("/reports/slow-movers/pdf")

    assert response.status_code == 200
    assert "application/pdf" in response.headers["content-type"]
    assert "slow_movers.pdf" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")

def test_export_turnover_pdf():
    response = client.get("/reports/turnover/pdf")

    assert response.status_code == 200
    assert "application/pdf" in response.headers["content-type"]
    assert "turnover.pdf" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


def test_product_has_catalog_fields():
    response = client.post(
        "/products",
        json={
            "name": "Catalog Fields Test Product",
            "quantity": 7,
            "reorder_point": 3,
            "unit_price": 4.25,
            "unit_cost": 1.5
        }
    )
    assert response.status_code == 200
    product_id = response.json()["product"]["id"]

    product = client.get(f"/products/{product_id}").json()
    for field in ("id", "sku", "name", "category", "supplier", "unit_cost",
                  "unit_price", "reorder_point", "quantity", "is_active"):
        assert field in product
    assert product["unit_price"] == 4.25
    assert product["quantity"] == 7


def test_put_without_price_keeps_price():
    # The IoT listener only sends name + quantity; that must not wipe the price
    response = client.post(
        "/products",
        json={"name": "Keep Price Test", "quantity": 5,
              "reorder_point": 2, "unit_price": 9.99}
    )
    product_id = response.json()["product"]["id"]

    response = client.put(
        f"/products/{product_id}",
        json={"name": "Keep Price Test", "quantity": 3}
    )
    assert response.status_code == 200

    product = client.get(f"/products/{product_id}").json()
    assert product["unit_price"] == 9.99
    assert product["reorder_point"] == 2
    assert product["quantity"] == 3


def test_duplicate_sku_rejected():
    first = client.post(
        "/products",
        json={"name": "SKU Test A", "quantity": 1, "sku": "TEST-DUP-SKU"}
    )
    second = client.post(
        "/products",
        json={"name": "SKU Test B", "quantity": 1, "sku": "TEST-DUP-SKU"}
    )
    assert first.status_code in (200, 400)  # 400 if left over from an earlier run
    assert second.status_code == 400
    assert second.json()["detail"] == "SKU already exists"


def test_delete_supplier_in_use_deactivates():
    supplier = client.post(
        "/suppliers",
        json={"name": "In Use Supplier", "email": "inuse@example.com",
              "phone": "5625550199"}
    ).json()["supplier"]

    client.post(
        "/products",
        json={"name": "Product With Supplier", "quantity": 1,
              "supplier_id": supplier["id"]}
    )

    response = client.delete(f"/suppliers/{supplier['id']}")
    assert response.status_code == 200

    ids = [s["id"] for s in client.get("/suppliers").json()]
    assert supplier["id"] not in ids
