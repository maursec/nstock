# NStock Backend API

Python + FastAPI backend for NStock. It stores everything in MySQL and requires a login for almost every endpoint.

## 1. Set up the database

In MySQL Workbench (or the `mysql` command), run these files from `database/`, in this order:

1. `nstock_schema.sql`
2. `nstock_seed.sql`
3. `nstock_seed_refresh.sql`

Run the seed and refresh again before a demo, and after running the tests (the tests add and delete rows).

## 2. Create `backend/.env`

Copy `backend/.env.example` to `backend/.env` and fill in your MySQL password and a random `JWT_SECRET_KEY` (32+ characters). `.env` is in `.gitignore`, so it never gets committed.

```bash
cp backend/.env.example backend/.env
python -c "import secrets; print(secrets.token_hex(32))"   # paste this as JWT_SECRET_KEY
```

## 3. Install and run

Run these from the **repo root** (not from inside `backend/`), because `main.py` imports `backend.database`:

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload
```

On Windows, use `py` instead of `python`. Then open http://127.0.0.1:8000/docs.

## Logging in

The seed creates three demo users. All use the password `nstock-demo`:

| Email | Role |
|---|---|
| maria@nstock.test | owner |
| devon@nstock.test | staff |
| aisha@nstock.test | staff |

`POST /login` returns an `access_token`. Send it on every other request as `Authorization: Bearer <token>`. In `/docs`, click **Authorize** and paste the token. Tokens last 60 minutes.

Owners can create, change, and delete products, suppliers, and purchase orders. Staff can view everything and record stock movements.

## Endpoints

| Area | Endpoints |
|---|---|
| Login | `POST /login` |
| Health | `GET /`, `GET /health` (no login needed) |
| Products | `GET/POST /products`, `GET/PUT/DELETE /products/{id}` |
| Suppliers | `GET/POST /suppliers`, `GET/PUT/DELETE /suppliers/{id}` |
| Purchase orders | `GET/POST /purchase-orders`, `GET/PUT/DELETE /purchase-orders/{id}` |
| Stock | `GET/POST /stock-transactions` (`IN` or `OUT`) |
| Reorder | `GET /low-stock`, `GET /reorder-recommendations` |
| Reports | `GET /reports/slow-movers`, `GET /reports/turnover`, plus `/csv` and `/pdf` versions of each |

Products: `name` and `quantity` are required. `sku`, `unit_price`, `unit_cost`, `reorder_point`, `category_id`, and `supplier_id` are optional. On `PUT`, any optional field you leave out keeps its current value.

Deleting a product or supplier deactivates it, so its history stays intact.

## Tests

```bash
python -m pytest backend -v
```

The tests use the real database, so reload the seed and refresh afterward. `test_login.py` logs in as the demo users, so the seed must be loaded first.
