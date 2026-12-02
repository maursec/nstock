# NStock — Angular frontend/UI/UX only

This standalone Angular 19 project is a **frontend demonstration**. It does not require Python, FastAPI, MySQL, or a running backend. Data changes are held in browser memory and reset on reload.

## Run in VS Code

1. Open the `nstock_angular_uiux_seeded` folder (the folder containing `package.json`) in VS Code.
2. Install Node.js LTS if needed.
3. Open Terminal > New Terminal and run:

```bash
npm install
npm start
```

4. Wait for the Angular build to finish, then open http://localhost:4200/ in your browser.

If the terminal shows a compiler error, fix that before opening localhost. Stop the server with Ctrl+C.

## Pages
Dashboard, Products, Stock Movements, Purchase Orders, Suppliers, and Team. Forms and edits are demo interactions only.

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
Start the existing MySQL database and FastAPI backend on localhost:8000. Verify GET /products at http://localhost:8000/docs. From this frontend folder run npm install and npm start, then open http://localhost:4200 and select Products. Add a name and whole nonnegative quantity, save, and refresh the browser and reopen Products to verify persistence. Only Products GET and POST are live; all other pages remain independent demo data. SKU, price, category, edit and delete are not exposed in this live UI. No backend changes are included. The backend must allow the Angular origin http://localhost:4200 and have its seed user (ID 1) for positive initial quantities.
