# M18 Shipping & Delivery — MySQL 8.x External Acceptance Test Handoff

> **Status:** `PENDING EXTERNAL EXECUTION` — Local SQLite/Vitest checks are complete; live MySQL 8.x `SELECT ... FOR UPDATE` concurrency verification must be executed on a host with MySQL 8.x.

---

## 1. Environment Requirements

- **Database:** MySQL `8.0.16+` (InnoDB storage engine required).
- **Python Environment:** Project `.venv` (`backend/.venv`) with `backend/requirements.txt` installed (`pymysql`, `sqlalchemy`, `alembic`, `pytest`).
- **Disposable Test Database:** A dedicated empty/disposable MySQL database (e.g., `nexora_m18_test`).

> [!CAUTION]
> **Never** point `NEXORA_TEST_MYSQL_URL` at a production database or any database containing data you need to preserve. Back up any existing data before running migrations or tests.

---

## 2. Configuration & Pre-Flight

1. Verify MySQL 8.x and InnoDB engine support:
   ```sql
   SELECT VERSION();
   SHOW ENGINES;
   ```
2. Apply all Alembic migrations (`0001_stage1_foundation` through `0007_shipping`) against the disposable test database:
   ```powershell
   cd backend
   $env:DATABASE_URL="mysql+pymysql://<USER>:<PASSWORD>@<HOST>:3306/<TEST_DB>"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
3. Set `NEXORA_TEST_MYSQL_URL` using a placeholder-style MySQL connection string (replace `<USER>`, `<PASSWORD>`, `<HOST>`, `<TEST_DB>` with your disposable test credentials):
   ```powershell
   $env:NEXORA_TEST_MYSQL_URL="mysql+pymysql://<USER>:<PASSWORD>@<HOST>:3306/<TEST_DB>"
   ```

---

## 3. Execution Commands

### Focused MySQL Concurrency Test
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_m18_shipping.py -k mysql -v
```

### Full Relevant Backend Regression Suite
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_m18_shipping.py backend/tests/test_stage_b1_5_shipping.py backend/tests/test_m05_orders.py backend/tests/test_stage_b1_4_finance_and_returns.py -v
```

---

## 4. Expected Concurrency Outcome

In `test_m18_mysql_concurrent_split_shipment_oversell_prevention`:
- An order item has `fulfilled_quantity = 5.0000` and `Inventory.current_quantity = 20.0000`.
- Two concurrent threads open separate MySQL sessions/connections and each attempt to ship `3` units (`3 + 3 = 6 > 5`).
- **Expected:**
  - Exactly **1** transaction succeeds (`"ok"`), and **1** competing transaction fails (`"err"`).
  - Persisted state contains **1** `Shipment`, **1** `ShipmentItem` (`quantity = 3.0000`), **1** `ShipmentEvent`, and **1** Tier 1 `AuditLog` (`M18_SHIPPING`).
  - Zero overselling and zero partial/orphan rows remain from the rejected transaction.
  - `OrderItem.fulfilled_quantity` remains `5.0000` and `Inventory.current_quantity` remains `20.0000`.

---

## 5. Tester Result Recording Template

- **Tester Name / ID (Optional):** `<pending>`
- **Test Date:** `<YYYY-MM-DD>`
- **MySQL Version:** `<e.g. 8.0.xx>`
- **Test Command:** `<exact command executed>`
- **Counts:** `<X passed, Y failed, Z skipped>`
- **Failure Logs (if any):** `<none / paste output>`
- **Final Verdict:** `<PASS / FAIL>`

| Verification | Result |
|---|---|
| MySQL version | Pending |
| InnoDB verification | Pending |
| Alembic migration | Pending |
| Concurrent shipment test | Pending |
| Persisted-row assertions | Pending |
| No overselling | Pending |
| Inventory unchanged | Pending |
| Fulfilled quantity unchanged | Pending |
| Full backend regression | Pending |
