# M18 Shipping & Delivery — MySQL 8.x External Acceptance Test Handoff

> **Status:** `COMPLETED` — Verified on MySQL `8.0.46` (`InnoDB`, isolated `nexora_test_db` at `0008_demo_users`): `test_m18_mysql_concurrent_split_shipment_oversell_prevention` passed alongside all 6 SQLite/OpenAPI tests in `backend/tests/test_m18_shipping.py` (`7/7` passing).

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
2. Apply all Alembic migrations (`0001_stage1_foundation` through `0008_demo_users`) against the disposable test database:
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

## 5. Recorded Verification Result

- **Test Date:** `2026-12-06`
- **MySQL Version:** `8.0.46` (`InnoDB`, isolated database `nexora_test_db`)
- **Test Command:** `pytest tests/test_m18_shipping.py -v` (with `NEXORA_TEST_MYSQL_URL` pointing to `nexora_test_db`)
- **Counts:** `7 passed, 0 failed, 0 skipped` (`6` OpenAPI/SQLite tests + `test_m18_mysql_concurrent_split_shipment_oversell_prevention`)
- **Failure Logs:** `none`
- **Final Verdict:** `PASS (COMPLETED)`

| Verification | Result |
|---|---|
| MySQL version | Verified (`8.0.46`) |
| InnoDB verification | Verified |
| Alembic migration | Verified (`0001`–`0008_demo_users`) |
| Concurrent shipment test | `PASSED` (`test_m18_mysql_concurrent_split_shipment_oversell_prevention`) |
| Persisted-row assertions | Verified (`1` Shipment, `1` ShipmentItem, `1` ShipmentEvent, `1` Tier 1 AuditLog) |
| No overselling | Verified |
| Inventory unchanged | Verified (`20.0000`) |
| Fulfilled quantity unchanged | Verified (`5.0000`) |
