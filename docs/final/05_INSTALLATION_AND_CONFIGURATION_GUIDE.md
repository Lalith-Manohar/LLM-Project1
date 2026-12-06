# 05 — Installation and Configuration Guide

This guide describes how to set up and run NEXORA in a developer-controlled local environment without exposing secrets or machine-specific paths.

## 1. Prerequisites
- **Python:** `3.10`–`3.12` (verified on Python `3.12.7`).
- **Node.js & npm:** Node `>= 18` / `24.x` and `npm` (verified on Node `v24.21.0`, `npm 11.19.0`).
- **MySQL 8.x:** Required for live database persistence, Alembic migrations, and MySQL concurrency features (`InnoDB`, `utf8mb4`). *(Isolated SQLite unit/API tests can run without a running MySQL server.)*

## 2. Backend Setup
From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a local `.env` file from the template (never commit `.env` or real passwords):

```powershell
Copy-Item .env.example .env
```

### Environment Variables (`backend/.env.example` & `app/core/config.py`)
| Variable | Safe Placeholder / Default | Purpose |
| :--- | :--- | :--- |
| `PROJECT_NAME` | `"NEXORA Retail Management & Intelligence System"` | FastAPI title |
| `VERSION` | `"0.1.0"` | API version |
| `ENVIRONMENT` | `"development"` | Runtime environment (`development` / `production`) |
| `DEBUG` | `True` | Debug flag |
| `API_V1_STR` | `"/api/v1"` | Base API route prefix |
| `DB_HOST` | `"localhost"` | MySQL 8 host |
| `DB_PORT` | `3306` | MySQL 8 port |
| `DB_USER` | `"root"` | Developer MySQL user |
| `DB_PASSWORD` | `""` *(set locally, never commit)* | MySQL password |
| `DB_NAME` | `"nexora_db"` | Target schema name |
| `TEST_DATABASE_URL` | `""` *(optional dedicated test DB)* | Explicit MySQL integration test URL (cannot match `DB_NAME` or prod-like names) |
| `ENABLE_DEV_OUTBOX_WORKER` | `False` | Keeps in-process outbox worker disabled by default |
| `MODELS_DIR` | `"ml/models"` | Pre-trained `.joblib` model directory |

## 3. Database Migration (Developer-Controlled Database)
Once your local MySQL 8 instance is running and `nexora_db` exists:

```powershell
cd backend
alembic upgrade head
```

This applies migrations `0001_stage1_foundation` through `0007_shipping`.

*(Optional demo seeding for local development only — never run against shared/production databases):*
- Stage B1–B3 seed modules live under `backend/app/seeds/` (e.g., `python -m app.seeds.catalog_seed --dry-run`).
- Tier 2 outbox CLI worker: `python -m app.cli.outbox_worker --once`.

## 4. Frontend Setup

```powershell
cd frontend
npm install
```

Optional frontend API base URL override in `frontend/.env.local`:
```env
VITE_API_BASE_URL=http://localhost:8000
```

## 5. Starting Backend and Frontend

**Terminal 1 — Backend API:**
```powershell
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Swagger UI: `http://127.0.0.1:8000/docs`
- Health / Readiness: `http://127.0.0.1:8000/health`, `http://127.0.0.1:8000/ready`

**Terminal 2 — Frontend SPA:**
```powershell
cd frontend
npm run dev
```
- Application URL: `http://localhost:5173`

## 6. Running Tests and Production Build

**Backend (from repository root, using `pytest.ini`):**
```powershell
# Focused SQLite/API regression gate (does not require live MySQL)
python -m pytest backend/tests/test_sys02_audit_api.py backend/tests/test_stage_b1_6_sys02_audit_and_worker.py backend/tests/test_stage_m09_sys02_m01_integration.py backend/tests/test_stage_b1_seeds.py backend/tests/test_stage_b2_seeds.py backend/tests/test_stage_b3_seeds.py backend/tests/test_stage_b4_uci_import.py -v

# UCI SKU-mapping suite
python -m pytest backend/tests/test_stage2f_uci_sku_mapping.py -v
```

**Frontend (`frontend/`):**
```powershell
npm test -- --run
npm run typecheck
npm run build
```

## 7. Common Setup Issues
- **`/ready` returns `degraded`:** MySQL 8 is stopped or `DB_*` credentials in `backend/.env` do not match your local server.
- **`503 Service Unavailable` on DB endpoints:** Schema has not been migrated (`alembic upgrade head`) or MySQL is unreachable.
- **CORS errors in browser:** Ensure frontend runs on `http://localhost:5173` or `http://127.0.0.1:5173` (configured in `backend/app/main.py`).

See also: [06 — Testing & Verification Report](06_TESTING_AND_VERIFICATION_REPORT.md) | [07 — Known Issues, Limitations & Future Work](07_KNOWN_ISSUES_LIMITATIONS_AND_FUTURE_WORK.md).
