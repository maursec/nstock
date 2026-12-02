# Design Decisions

A running log of the choices we make and why. This feeds the System Design section of the final report.

Each entry: date, the decision, the options we considered, and the reason.

---

## YYYY-MM-DD: Example — MySQL as the database
**Options considered:** MySQL, PostgreSQL, SQLite
**Decision:** MySQL
**Why:** Matches the course's suggested stack for an inventory system, the team has experience with it, and free hosting options exist. SQLite stays an option for a desktop build.


## 2026-10-24: Forecasting as a feature
**Options considered:** Keeping it, testing a yr's worth of seed data
**Decision:** Remove forecasting as a feature
**Why:** Keeps the application lightweight and streamlines us to a finished product.

## 2026-11-15: Keep stock as a ledger; deactivate instead of delete
**Options considered:** A `quantity` column on products, or a `stock_movements` ledger
**Decision:** Keep the ledger. On-hand quantity is the sum of a product's movements (the `product_stock` view).
**Why:** Every sale, receipt, and adjustment is recorded, so a count can always be explained, and the turnover and slow-mover reports need that history. Setting a quantity through the API records an adjustment instead of overwriting the number. Products and suppliers are deactivated rather than deleted, so their history stays intact and foreign keys don't block the delete.

## 2026-11-16: Database access library
**Options considered:** SQLAlchemy, mysql-connector-python with SQL queries
**Decision:** mysql-connector-python with parameterized queries
**Why:** The backend was already written this way and the queries are simple. Parameterized queries (`%s`) also cover the SQL-injection requirement in the proposal.

## 2026-12-01: Reorder quantity
**Options considered:** Refill to the reorder point (`reorder_point - on_hand`), or order up to a target level
**Decision:** Order up to twice the reorder point (`2 x reorder_point - on_hand`)
**Why:** Refilling only to the reorder point meant one sale after a delivery put the product straight back on the low-stock list (Trail Mix: an order of 2). Ordering up to a target level is standard practice. A per-product order quantity is future work.

## 2026-12-01: Demo logins
**Options considered:** Placeholder password hashes in the seed, or real hashes for known demo passwords
**Decision:** The seed users get a real bcrypt hash of the password `nstock-demo`
**Why:** With placeholder hashes nobody could log in, so the frontend and IoT listener couldn't reach any protected endpoint. The demo password is for the prototype only; a real deployment would create users with their own passwords.
