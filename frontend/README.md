# NStock — Angular frontend

Angular 19 app for NStock. The **Sign in** screen and the **Products** page use the live backend (FastAPI + MySQL). The other pages still show demo data held in browser memory.

## Run it

1. Start MySQL and the backend first (see `backend/README.md`). The backend must be running at http://localhost:8000.
2. Install Node.js LTS from nodejs.org if you don't have it.
3. From the `frontend` folder:

```bash
npm install
npm start
```

4. When the terminal shows `Local: http://localhost:4200/`, open that address. Stop the server with Ctrl+C.

## Sign in

The seed creates three demo users. All use the password `nstock-demo`.

| Email | Role | Can do |
|---|---|---|
| maria@nstock.test | Owner | Everything, including adding products |
| devon@nstock.test | Staff | View data, record stock movements |
| aisha@nstock.test | Staff | Same as Devon |

Sessions last 60 minutes. When a session expires, the app returns to the sign-in screen.

## Pages
Dashboard, Products, Stock Movements, Purchase Orders, Suppliers, and Team. Products is live (load, add with SKU, price and reorder point). The others are demo interactions only.

## Demo data alignment
- Based on `nstock_schema(1).sql`, `nstock_seed(1).sql`, and `nstock_seed_refresh.sql` supplied for the group project.
- 15 original products (including one discontinued) plus the refreshed `HOM-901` Scented Candle (Pumpkin Spice), with 23 units on hand.
- The SQL refresh assigns this candle the first category (Beverages) and first supplier (Acme Distributing); the frontend preserves that exact assignment even though it is unusual.
- The candle's relative-date stock movements are represented as illustrative demo rows; the frontend does not execute SQL or compute database reports.
- All other displayed seed history remains sample data; the date shifting performed by SQL is not applied to the older demo rows.
- Existing Angular template arrow-function errors have been fixed by moving counts to TypeScript getters.

## Scope
Only Angular frontend UI/UX files are included. No backend, database, or tests have been modified.

## Live Products integration
Products are loaded from `GET /products` and saved with `POST /products`, using the login token from `POST /login`. Code: `src/app/inventory.service.ts`. Adding products needs an owner account; staff accounts get a clear message instead.
