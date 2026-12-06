# NEXORA — Project Overview

- **Project:** NEXORA – AI-Powered Retail Management & Intelligence System
- **Document Version:** 2.1 — Integrated MySQL 8 & Multi-Module Prototype Alignment
- **Last Updated:** 02 December 2026
- **Repository Baseline:** `Lalith-Manohar/LLM-Project1` (Branch `feat/m02-supplier-management` integrated on top of `main` `968602c`)

> [!IMPORTANT]
> **Purpose & Scope Distinction:** This document is the concise architectural entry point for **NEXORA**. Detailed specifications live in [Section 11](#11-documentation-references-and-version-history) and [`DEVELOPER_INTEGRATION_GUIDE.md`](DEVELOPER_INTEGRATION_GUIDE.md).
> - **Implemented End-to-End (Backend + MySQL 8 `nexora_db` + React SPA):** `M01` Product Management, `M02` Supplier Management, `M03` Customer Management (baseline), `M04` Sales Management, `M05` Order Management, `M06` Business Intelligence, `M08` Product Lifecycle Intelligence, `M12` Demand Forecasting, and `M14` Predictive Planner (prototype), with Alembic migrations `0001`–`0007_shipping` (`44` tables) and `.\start.ps1` persistent launcher.
> - **Backend Foundation Only:** `M09` (`inventory_foundation.py`) and `SYS-02` (`audit_service.py`, `outbox_worker.py`).
> - **Planned / Not Yet Implemented (Hidden in UI):** `M07`, `M10`, `M11`, `M13`, `M15`–`M18`.

> [!NOTE]
> **Current implementation snapshot (7 December 2026):** This document contains older status text below. For current implementation, use [Implementation Status Reconciliation](IMPLEMENTATION_STATUS_RECONCILIATION.md) and [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md). The repository root README at baseline `eca18aff4c436fa81868a45d9786e1a97196da0c` identifies M01–M18 and SYS-01–SYS-04 as implemented; Alembic migrations reach `0008_demo_users` (45 tables reported). Implementation is not equivalent to complete runtime verification. M18's MySQL concurrency test is separately verified 7/7 on MySQL 8.0.46 / InnoDB. Historical UCI analytics remain GBP and operational demo data INR. Workspace/demo-user context is not identity-backed authentication or comprehensive RBAC.

> **Reading rule:** Treat the detailed architecture and design decisions below as design reference. Do not rely on its older implementation-status snapshot as current status.

---

## 1. Project Identity