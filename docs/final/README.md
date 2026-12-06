# NEXORA — Final Project Documentation

This directory contains the source-grounded technical documentation for **NEXORA — AI-Powered Retail Management & Intelligence System**, aligned with the codebase on branch `seed` (HEAD `4921579f960ffdca75015efa408b33b0b7005ade` plus verified M08, SYS-02, Alembic logging, and M14 test additions).

## Document Index

| Document | Coverage |
| :--- | :--- |
| [01 — Project Overview & Architecture](01_PROJECT_OVERVIEW_AND_ARCHITECTURE.md) | Business problem, capabilities, four-tier architecture, technology stack, ML/outbox integration, Mermaid architecture diagram |
| [02 — Module Implementation & Integration Guide](02_MODULE_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md) | Detailed breakdown of `M01`–`M18` and `SYS-01`–`SYS-04` with evidence-based verification statuses |
| [03 — Database & Data Model Guide](03_DATABASE_AND_DATA_MODEL_GUIDE.md) | Relational schema, constraints, transaction/locking patterns, Alembic `0001`–`0007`, seeds, UCI & PIT integrity, M08 date semantics, ER diagram |
| [04 — API Reference](04_API_REFERENCE.md) | Actual FastAPI routes (`/api/v1/*`, health/readiness), headers (`X-NEXORA-Workspace`, `X-Correlation-ID`), status codes, and security boundaries |
| [05 — Installation & Configuration Guide](05_INSTALLATION_AND_CONFIGURATION_GUIDE.md) | Prerequisites, backend/frontend setup, safe environment variables, migrations, running tests, and production build |
| [06 — Testing & Verification Report](06_TESTING_AND_VERIFICATION_REPORT.md) | Exact backend/frontend test results, full-suite qualification, and MySQL-only unverified behaviors |
| [07 — Known Issues, Limitations & Future Work](07_KNOWN_ISSUES_LIMITATIONS_AND_FUTURE_WORK.md) | Confirmed architectural/runtime limitations separated from proposed future enhancements |

## Related Pack

- [Learning & Viva Preparation Pack](../viva/README.md) — Student walkthrough, module notes, code flows, demo script, and 55-question viva bank.
