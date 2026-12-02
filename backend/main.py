import os
from dotenv import load_dotenv

# Read DB_PASSWORD, JWT_SECRET_KEY, etc. from backend/.env if it exists
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional
from fastapi.middleware.cors import CORSMiddleware
from backend.database import get_db_connection
from uuid import uuid4
import csv
import io
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from backend.auth import (
    verify_password,
    create_access_token,
    get_current_user,
    require_owner
)

app = FastAPI(title="NStock API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
class Product(BaseModel):
    name: str
    quantity: int
    reorder_point: int = 0
    # Optional catalog fields. On PUT, a field that isn't sent keeps its
    # current value, so clients that only send name + quantity (like the
    # IoT listener) don't wipe prices or reorder points.
    sku: Optional[str] = Field(default=None, max_length=50)
    unit_price: Optional[float] = Field(default=None, ge=0)
    unit_cost: Optional[float] = Field(default=None, ge=0)
    category_id: Optional[int] = None
    supplier_id: Optional[int] = None

class LoginRequest(BaseModel):
    email: str
    password: str


@app.post("/login")
def login(data: LoginRequest):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT user_id, full_name, email,
                   password_hash, role
            FROM users
            WHERE email = %s
            """,
            (data.email,)
        )

        user = cursor.fetchone()

        if not user or not verify_password(
            data.password, user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        token = create_access_token(
            user["user_id"], user["role"]
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "role": user["role"]
        }

    finally:
        cursor.close()
        connection.close()

@app.get("/")
def home():
    return {"message": "Welcome to NStock API"}

@app.get("/health")
def health():
    return {"status": "ok"}

PRODUCT_SELECT = """
    SELECT
        p.product_id AS id,
        p.sku,
        p.name,
        c.name AS category,
        sup.name AS supplier,
        p.category_id,
        p.supplier_id,
        CAST(p.unit_cost AS DOUBLE) AS unit_cost,
        CAST(p.unit_price AS DOUBLE) AS unit_price,
        p.reorder_point,
        CAST(COALESCE(SUM(sm.quantity), 0) AS SIGNED) AS quantity,
        p.is_active = 1 AS is_active
    FROM products p
    LEFT JOIN categories c ON c.category_id = p.category_id
    LEFT JOIN suppliers sup ON sup.supplier_id = p.supplier_id
    LEFT JOIN stock_movements sm ON sm.product_id = p.product_id
    WHERE p.is_active = 1
"""

PRODUCT_GROUP_BY = """
    GROUP BY p.product_id, p.sku, p.name, c.name, sup.name, p.category_id,
             p.supplier_id, p.unit_cost, p.unit_price, p.reorder_point, p.is_active
"""


def _clean_product(row):
    row["is_active"] = bool(row["is_active"])
    return row


@app.get("/products", dependencies=[Depends(get_current_user)])
def get_products():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(PRODUCT_SELECT + PRODUCT_GROUP_BY + " ORDER BY p.product_id")
        return [_clean_product(row) for row in cursor.fetchall()]

    finally:
        cursor.close()
        connection.close()


@app.get("/products/{product_id}", dependencies=[Depends(get_current_user)])
def get_product(product_id: int):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            PRODUCT_SELECT + " AND p.product_id = %s " + PRODUCT_GROUP_BY,
            (product_id,)
        )
        row = cursor.fetchone()

        if row is None:
            raise HTTPException(status_code=404, detail="Product not found")

        return _clean_product(row)

    finally:
        cursor.close()
        connection.close()


def _check_product_fields(product: Product, cursor):
    if product.reorder_point < 0:
        raise HTTPException(
            status_code=400,
            detail="Reorder point cannot be negative"
        )

    if product.category_id is not None:
        cursor.execute(
            "SELECT category_id FROM categories WHERE category_id = %s",
            (product.category_id,)
        )
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="Category not found")

    if product.supplier_id is not None:
        cursor.execute(
            "SELECT supplier_id FROM suppliers WHERE supplier_id = %s AND is_active = 1",
            (product.supplier_id,)
        )
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="Supplier not found")


@app.post("/products")
def add_product(product: Product, user: dict = Depends(require_owner)):
    if product.quantity < 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity cannot be negative"
        )

    if product.reorder_point < 0:
        raise HTTPException(
            status_code=400,
            detail="Reorder point cannot be negative"
        )

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        _check_product_fields(product, cursor)

        # Use the SKU the user typed; generate one only if it's blank
        sku = (product.sku or "").strip() or f"SKU-{uuid4().hex[:8].upper()}"

        cursor.execute(
            "SELECT product_id FROM products WHERE sku = %s", (sku,)
        )
        if cursor.fetchone() is not None:
            raise HTTPException(status_code=400, detail="SKU already exists")

        cursor.execute("""
            INSERT INTO products
                (sku, name, category_id, supplier_id,
                 unit_cost, unit_price, reorder_point)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            sku, product.name, product.category_id, product.supplier_id,
            product.unit_cost or 0, product.unit_price or 0,
            product.reorder_point
        ))

        product_id = cursor.lastrowid

        # Starting stock is recorded in the ledger, by the logged-in user
        if product.quantity > 0:
            cursor.execute("""
                INSERT INTO stock_movements
                    (product_id, user_id, movement_type, quantity, note)
                VALUES (%s, %s, %s, %s, %s)
            """, (product_id, int(user["sub"]), "receive",
                  product.quantity, "Starting quantity"))

        connection.commit()

        return {
            "message": "Product added successfully",
            "product": {
                "id": product_id,
                "sku": sku,
                "name": product.name,
                "quantity": product.quantity,
                "reorder_point": product.reorder_point,
                "unit_price": product.unit_price or 0,
                "unit_cost": product.unit_cost or 0
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


@app.put("/products/{product_id}")
def update_product(
    product_id: int,
    updated_product: Product,
    user: dict = Depends(require_owner)
):
    if updated_product.quantity < 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity cannot be negative"
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        _check_product_fields(updated_product, cursor)

        cursor.execute("""
            SELECT product_id
            FROM products
            WHERE product_id = %s
            AND is_active = 1
            FOR UPDATE
        """, (product_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        cursor.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS quantity
            FROM stock_movements
            WHERE product_id = %s
        """, (product_id,))

        current_quantity = cursor.fetchone()["quantity"]
        difference = updated_product.quantity - current_quantity

        # Only update the fields the client actually sent
        sent = updated_product.model_fields_set
        columns = {"name": updated_product.name}
        for field in ("sku", "category_id", "supplier_id",
                      "unit_cost", "unit_price", "reorder_point"):
            if field in sent and getattr(updated_product, field) is not None:
                columns[field] = getattr(updated_product, field)

        if "sku" in columns:
            cursor.execute(
                "SELECT product_id FROM products WHERE sku = %s AND product_id <> %s",
                (columns["sku"], product_id)
            )
            if cursor.fetchone() is not None:
                raise HTTPException(status_code=400, detail="SKU already exists")

        assignments = ", ".join(f"{column} = %s" for column in columns)
        cursor.execute(
            f"UPDATE products SET {assignments} WHERE product_id = %s",
            (*columns.values(), product_id)
        )

        if difference != 0:
            cursor.execute("""
                INSERT INTO stock_movements
                    (product_id, user_id, movement_type, quantity, note)
                VALUES (%s, %s, %s, %s, %s)
            """, (product_id, int(user["sub"]), "adjustment",
                  difference, "Count updated"))

        connection.commit()

        return {
            "message": "Product updated successfully",
            "product": {
                "id": product_id,
                "name": updated_product.name,
                "quantity": updated_product.quantity
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


@app.delete("/products/{product_id}", dependencies=[Depends(require_owner)])
def delete_product(product_id: int):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE products
            SET is_active = 0
            WHERE product_id = %s
            AND is_active = 1
        """, (product_id,))

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        connection.commit()

        return {"message": "Product deleted successfully"}

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()

# Supplier Model
class Supplier(BaseModel):
    name: str
    email: str
    phone: str


@app.get("/suppliers", dependencies=[Depends(get_current_user)])
def get_suppliers():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                supplier_id AS id,
                name,
                email,
                phone
            FROM suppliers
            WHERE is_active = 1
            ORDER BY supplier_id
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()


@app.get("/suppliers/{supplier_id}", dependencies=[Depends(get_current_user)])
def get_supplier(supplier_id: int):
    suppliers = get_suppliers()

    for supplier in suppliers:
        if supplier["id"] == supplier_id:
            return supplier

    raise HTTPException(
        status_code=404,
        detail="Supplier not found"
    )



@app.post("/suppliers", dependencies=[Depends(require_owner)])
def add_supplier(supplier: Supplier):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO suppliers (name, email, phone)
            VALUES (%s, %s, %s)
        """, (supplier.name, supplier.email, supplier.phone))

        supplier_id = cursor.lastrowid

        connection.commit()

        return {
            "message": "Supplier added successfully",
            "supplier": {
                "id": supplier_id,
                "name": supplier.name,
                "email": supplier.email,
                "phone": supplier.phone
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()

    suppliers.append(new_supplier)

    return {
        "message": "Supplier added successfully",
        "supplier": new_supplier
    }

@app.put("/suppliers/{supplier_id}", dependencies=[Depends(require_owner)])
def update_supplier(supplier_id: int, updated_supplier: Supplier):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT supplier_id
            FROM suppliers
            WHERE supplier_id = %s
            AND is_active = 1
        """, (supplier_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Supplier not found"
            )

        cursor.execute("""
            UPDATE suppliers
            SET name = %s, email = %s, phone = %s
            WHERE supplier_id = %s
        """, (
            updated_supplier.name,
            updated_supplier.email,
            updated_supplier.phone,
            supplier_id
        ))

        connection.commit()

        return {
            "message": "Supplier updated successfully",
            "supplier": {
                "id": supplier_id,
                "name": updated_supplier.name,
                "email": updated_supplier.email,
                "phone": updated_supplier.phone
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()



@app.delete("/suppliers/{supplier_id}", dependencies=[Depends(require_owner)])
def delete_supplier(supplier_id: int):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Deactivate instead of DELETE: products and purchase orders still
        # point to this supplier, so a real DELETE fails on the foreign key.
        cursor.execute("""
            UPDATE suppliers
            SET is_active = 0
            WHERE supplier_id = %s
            AND is_active = 1
        """, (supplier_id,))

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Supplier not found"
            )

        connection.commit()

        return {
            "message": "Supplier deleted successfully"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


# Purchase Order Model
class PurchaseOrder(BaseModel):
    product_id: int
    supplier_id: int
    quantity: int


@app.get("/purchase-orders", dependencies=[Depends(get_current_user)])
def get_purchase_orders():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                po.po_id AS id,
                poi.product_id,
                po.supplier_id,
                poi.quantity,
                po.status
            FROM purchase_orders po
            JOIN purchase_order_items poi
                ON po.po_id = poi.po_id
            ORDER BY po.po_id, poi.po_item_id
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()


@app.get("/purchase-orders/{order_id}", dependencies=[Depends(get_current_user)])
def get_purchase_order(order_id: int):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                po.po_id AS id,
                poi.product_id,
                po.supplier_id,
                poi.quantity,
                po.status
            FROM purchase_orders po
            JOIN purchase_order_items poi
                ON po.po_id = poi.po_id
            WHERE po.po_id = %s
            ORDER BY poi.po_item_id
        """, (order_id,))

        orders = cursor.fetchall()

        if not orders:
            raise HTTPException(
                status_code=404,
                detail="Purchase order not found"
            )

        return orders

    finally:
        cursor.close()
        connection.close()


@app.post("/purchase-orders", dependencies=[Depends(require_owner)])
def add_purchase_order(order: PurchaseOrder):
    if order.quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero"
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT supplier_id
            FROM suppliers
            WHERE supplier_id = %s
            AND is_active = 1
        """, (order.supplier_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Supplier not found"
            )

        cursor.execute("""
            SELECT product_id
            FROM products
            WHERE product_id = %s
            AND is_active = 1
        """, (order.product_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        cursor.execute("""
            INSERT INTO purchase_orders
                (supplier_id, created_by, status, order_date)
            VALUES (%s, %s, %s, CURDATE())
        """, (order.supplier_id, 1, "draft"))

        order_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO purchase_order_items
                (po_id, product_id, quantity, unit_cost)
            VALUES (%s, %s, %s, %s)
        """, (
            order_id,
            order.product_id,
            order.quantity,
            0.00
        ))

        connection.commit()

        return {
            "message": "Purchase order added successfully",
            "purchase_order": {
                "id": order_id,
                "product_id": order.product_id,
                "supplier_id": order.supplier_id,
                "quantity": order.quantity,
                "status": "draft"
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


@app.put("/purchase-orders/{order_id}", dependencies=[Depends(require_owner)])
def update_purchase_order(order_id: int, updated_order: PurchaseOrder):
    if updated_order.quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero"
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT status
            FROM purchase_orders
            WHERE po_id = %s
            FOR UPDATE
        """, (order_id,))

        order = cursor.fetchone()

        if order is None:
            raise HTTPException(
                status_code=404,
                detail="Purchase order not found"
            )

        if order["status"] != "draft":
            raise HTTPException(
                status_code=400,
                detail="Only draft orders can be updated"
            )

        cursor.execute("""
            SELECT supplier_id
            FROM suppliers
            WHERE supplier_id = %s
            AND is_active = 1
        """, (updated_order.supplier_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Supplier not found"
            )

        cursor.execute("""
            SELECT product_id
            FROM products
            WHERE product_id = %s
            AND is_active = 1
        """, (updated_order.product_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        cursor.execute("""
            SELECT po_item_id
            FROM purchase_order_items
            WHERE po_id = %s
            FOR UPDATE
        """, (order_id,))

        items = cursor.fetchall()

        if len(items) != 1:
            raise HTTPException(
                status_code=400,
                detail="Only single-item orders can be updated"
            )

        cursor.execute("""
            UPDATE purchase_orders
            SET supplier_id = %s
            WHERE po_id = %s
        """, (
            updated_order.supplier_id,
            order_id
        ))

        cursor.execute("""
            UPDATE purchase_order_items
            SET product_id = %s,
                quantity = %s
            WHERE po_item_id = %s
        """, (
            updated_order.product_id,
            updated_order.quantity,
            items[0]["po_item_id"]
        ))

        connection.commit()

        return {
            "message": "Purchase order updated successfully",
            "purchase_order": {
                "id": order_id,
                "product_id": updated_order.product_id,
                "supplier_id": updated_order.supplier_id,
                "quantity": updated_order.quantity,
                "status": "draft"
            }
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


@app.delete("/purchase-orders/{order_id}", dependencies=[Depends(require_owner)])
def delete_purchase_order(order_id: int):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT status
            FROM purchase_orders
            WHERE po_id = %s
            FOR UPDATE
        """, (order_id,))

        order = cursor.fetchone()

        if order is None:
            raise HTTPException(
                status_code=404,
                detail="Purchase order not found"
            )

        if order["status"] != "draft":
            raise HTTPException(
                status_code=400,
                detail="Only draft orders can be deleted"
            )

        cursor.execute("""
            DELETE FROM purchase_order_items
            WHERE po_id = %s
        """, (order_id,))

        cursor.execute("""
            DELETE FROM purchase_orders
            WHERE po_id = %s
        """, (order_id,))

        connection.commit()

        return {
            "message": "Purchase order deleted successfully"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


# Stock Transaction Model
class StockTransaction(BaseModel):
    product_id: int
    quantity: int
    transaction_type: str

@app.post("/stock-transactions")
def add_stock_transaction(
    transaction: StockTransaction,
    user: dict = Depends(get_current_user)
):
    if transaction.quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero"
        )

    if transaction.transaction_type not in ["IN", "OUT"]:
        raise HTTPException(
            status_code=400,
            detail="Transaction type must be IN or OUT"
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT product_id
            FROM products
            WHERE product_id = %s
            AND is_active = 1
            FOR UPDATE
        """, (transaction.product_id,))

        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        cursor.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS stock
            FROM stock_movements
            WHERE product_id = %s
        """, (transaction.product_id,))

        current_stock = cursor.fetchone()["stock"]

        if transaction.transaction_type == "OUT":
            if current_stock < transaction.quantity:
                raise HTTPException(
                    status_code=400,
                    detail="Not enough stock"
                )

            movement_type = "sale"
            quantity = -transaction.quantity

        else:
            movement_type = "receive"
            quantity = transaction.quantity

        cursor.execute("""
            INSERT INTO stock_movements
                (product_id, user_id, movement_type, quantity)
            VALUES (%s, %s, %s, %s)
        """, (
            transaction.product_id,
            int(user["sub"]),
            movement_type,
            quantity
        ))

        transaction_id = cursor.lastrowid

        connection.commit()

        return {
            "message": "Stock transaction added successfully",
            "transaction": {
                "id": transaction_id,
                "product_id": transaction.product_id,
                "quantity": transaction.quantity,
                "transaction_type": transaction.transaction_type
            },
            "current_stock": current_stock + quantity
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()

@app.get("/stock-transactions", dependencies=[Depends(get_current_user)])
def get_stock_transactions():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                movement_id AS id,
                product_id,
                ABS(quantity) AS quantity,
                CASE
                    WHEN quantity < 0 THEN 'OUT'
                    ELSE 'IN'
                END AS transaction_type
            FROM stock_movements
            ORDER BY movement_id
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

@app.get("/low-stock", dependencies=[Depends(get_current_user)])
def get_low_stock():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                p.product_id,
                p.sku,
                p.name,
                p.reorder_point,
                CAST(s.on_hand AS SIGNED) AS on_hand,
                p.supplier_id,
                sup.name AS supplier
            FROM products p
            JOIN product_stock s
                ON s.product_id = p.product_id
            LEFT JOIN suppliers sup
                ON sup.supplier_id = p.supplier_id
            WHERE p.is_active = TRUE
                AND s.on_hand <= p.reorder_point
            ORDER BY s.on_hand - p.reorder_point
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()


# Order up to twice the reorder point, so a single sale after the
# delivery doesn't put the product straight back on the low-stock list.
# See docs/decisions.md.
REORDER_TARGET_MULTIPLIER = 2


@app.get("/reorder-recommendations", dependencies=[Depends(get_current_user)])
def get_reorder_recommendations():
    products = get_low_stock()

    for product in products:
        target_level = product["reorder_point"] * REORDER_TARGET_MULTIPLIER
        product["target_level"] = target_level
        product["recommended_quantity"] = max(
            0,
            target_level - product["on_hand"]
        )

    return products

@app.get("/reports/slow-movers", dependencies=[Depends(get_current_user)])
def get_slow_movers():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                p.product_id,
                p.sku,
                p.name,
                s.on_hand,
                COALESCE(SUM(
                    CASE
                        WHEN m.created_at >= CURDATE() - INTERVAL 30 DAY
                        THEN -m.quantity
                    END
                ), 0) AS sold_30d,
                MAX(m.created_at) AS last_sale
            FROM products p
            JOIN product_stock s
                ON s.product_id = p.product_id
            LEFT JOIN stock_movements m
                ON m.product_id = p.product_id
                AND m.movement_type = 'sale'
            WHERE p.is_active = TRUE
                AND s.on_hand > 0
            GROUP BY p.product_id, p.sku, p.name, s.on_hand
            HAVING sold_30d <= 2
            ORDER BY sold_30d, last_sale
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

@app.get("/reports/turnover", dependencies=[Depends(get_current_user)])
def get_inventory_turnover():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                p.product_id,
                p.sku,
                p.name,
                COALESCE(SUM(
                    CASE
                        WHEN m.movement_type = 'sale'
                        AND m.created_at >= CURDATE() - INTERVAL 90 DAY
                        THEN -m.quantity
                    END
                ), 0) AS sold_90d,
                COALESCE(SUM(
                    CASE
                        WHEN m.created_at < CURDATE() - INTERVAL 90 DAY
                        THEN m.quantity
                    END
                ), 0) AS on_hand_start,
                COALESCE(SUM(m.quantity), 0) AS on_hand_now,
                ROUND(
                    COALESCE(SUM(
                        CASE
                            WHEN m.movement_type = 'sale'
                            AND m.created_at >= CURDATE() - INTERVAL 90 DAY
                            THEN -m.quantity
                        END
                    ), 0)
                    / NULLIF((
                        COALESCE(SUM(
                            CASE
                                WHEN m.created_at < CURDATE() - INTERVAL 90 DAY
                                THEN m.quantity
                            END
                        ), 0)
                        + COALESCE(SUM(m.quantity), 0)
                    ) / 2, 0), 2
                ) AS turnover_90d
            FROM products p
            LEFT JOIN stock_movements m
                ON m.product_id = p.product_id
            WHERE p.is_active = TRUE
            GROUP BY p.product_id, p.sku, p.name
            ORDER BY turnover_90d DESC
        """)

        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()    

@app.get("/reports/slow-movers/csv", dependencies=[Depends(get_current_user)])
def export_slow_movers_csv():
    products = get_slow_movers()

    output = io.StringIO()

    writer = csv.DictWriter(
        output,
        fieldnames=[
            "product_id",
            "sku",
            "name",
            "on_hand",
            "sold_30d",
            "last_sale"
        ]
    )

    writer.writeheader()
    writer.writerows(products)

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=slow_movers.csv"
        }
    )

@app.get("/reports/turnover/csv", dependencies=[Depends(get_current_user)])
def export_turnover_csv():
    products = get_inventory_turnover()

    output = io.StringIO()

    writer = csv.DictWriter(
        output,
        fieldnames=[
            "product_id",
            "sku",
            "name",
            "sold_90d",
            "on_hand_start",
            "on_hand_now",
            "turnover_90d"
        ]
    )

    writer.writeheader()
    writer.writerows(products)

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=turnover.csv"
        }
    )
@app.get("/reports/slow-movers/pdf", dependencies=[Depends(get_current_user)])
def export_slow_movers_pdf():
    products = get_slow_movers()

    output = io.BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(letter)
    )

    data = [
        ["Product ID", "SKU", "Name", "On Hand", "Sold (30 Days)", "Last Sale"]
    ]

    for product in products:
        data.append([
            str(product["product_id"]),
            str(product["sku"]),
            str(product["name"]),
            str(product["on_hand"]),
            str(product["sold_30d"]),
            str(product["last_sale"] or "N/A")
        ])

    table = Table(data, repeatRows=1)

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)
    ]))

    document.build([table])

    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=slow_movers.pdf"
        }
    )

@app.get("/reports/turnover/pdf", dependencies=[Depends(get_current_user)])
def export_turnover_pdf():
    products = get_inventory_turnover()

    output = io.BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(letter)
    )

    data = [
        ["Product ID", "SKU", "Name", "Sold (90 Days)",
         "Starting Stock", "Current Stock", "Turnover"]
    ]

    for product in products:
        data.append([
            str(product["product_id"]),
            str(product["sku"]),
            str(product["name"]),
            str(product["sold_90d"]),
            str(product["on_hand_start"]),
            str(product["on_hand_now"]),
            str(product["turnover_90d"])
            if product["turnover_90d"] is not None else "N/A"
        ])

    table = Table(data, repeatRows=1)

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)
    ]))

    document.build([table])

    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=turnover.pdf"
        }
    )