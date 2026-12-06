# NEXORA — Documentation Conflict Register

- **Baseline:** main at eca18aff4c436fa81868a45d9786e1a97196da0c
- **Reviewed:** 7 December 2026

| ID | Affected document | Historical / conflicting statement | Current evidence | Resolution |
|---|---|---|---|---|
| DOC-001 | PROJECT_OVERVIEW.md | Only a subset of modules are end-to-end; migrations stop at 0007 and 44 tables; several modules planned | Root README lists M01–M18 and SYS-01–SYS-04 as implemented; migration 0008_demo_users exists; README reports 45 tables | Original overview retained as a historical design document; current status is in IMPLEMENTATION_STATUS_RECONCILIATION.md |
| DOC-002 | final/02_MODULE_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md | M18 MySQL concurrency is skipped/unverified | M18 acceptance report records MySQL 8.0.46 / InnoDB and 7/7 passing | Dedicated acceptance evidence supersedes old M18 statement |
| DOC-003 | final/06_TESTING_AND_VERIFICATION_REPORT.md | MySQL unavailable and M18 concurrency skipped in that historical run | Separate later M18 acceptance report verifies its concurrency test | Retain as historical run; do not use it as current M18 result |
| DOC-004 | DEVELOPMENT_ROADMAP.md | 6 December snapshot says M12/M14/SYS-03/SYS-04 partial and M15 not developed | Current root README lists all modules and supporting capabilities implemented; route registry includes planner, anomaly, alerts and reports routers | Roadmap must distinguish implementation from verification |
| DOC-005 | API_DOCUMENTATION.md | Opening status banner says only health/readiness, forecast, experimental, stateless inventory recommendation and M01 are implemented | Current route registry includes products, customers, demo users, suppliers, sales, orders, POs, analytics, intelligence, anomalies, alerts, audit, reports, lifecycle, seasonality, returns, finance and shipping | Detailed endpoint reference retained; old status banner superseded. Endpoint-by-endpoint audit remains outstanding |
| DOC-006 | ML_DOCUMENTATION.md | Opening banner describes MySQL forecast persistence and operational ML integration as planned with zero live tables | Current README describes M12 as CSV ML plus MySQL forecasts; migrations and M12 routers include persistence-related paths | Technical model explanations retained; old status banner superseded pending detailed ML audit |
| DOC-007 | FEATURES_STATUS.md | Version 2.3 dated 25 November; baseline predates current integrated repository | Current README and route registry are later | Preserve historical FEAT-V2 identifiers; current snapshot is in IMPLEMENTATION_STATUS_RECONCILIATION.md. Full row-by-row refresh remains outstanding |
| DOC-008 | DATABASE_SCHEMA.md | Version 2.9 dated 27 November and historical schema snapshots | Current migration chain includes 0008_demo_users; root README reports 45 tables | Use Alembic migrations and ORM metadata as deployed-schema truth; detailed schema doc remains design reference pending complete audit |
| DOC-009 | Technical Blueprint v1.0.md | Contains early implementation snapshots tied to older commits | Current repo contains React 18 + TypeScript + Vite frontend, 18 modules and supporting routers | Use blueprint for design decisions; current source/reconciliation for implementation status |
| DOC-010 | final/06 and final/07 | Broad claims that live MySQL paths are unverified | M18 acceptance verifies one specific MySQL concurrency path | Narrow the claim: M18 is verified within its scope; do not generalize to M01, M12, M14 or SYS-02 locks |

## Resolution hierarchy

1. Code at the documented commit establishes what is wired into the application.
2. Alembic migrations and SQLAlchemy models establish current database implementation.
3. Named tests/acceptance reports establish only the behavior and environment they exercised.
4. Root README and IMPLEMENTATION_STATUS_RECONCILIATION.md provide the current high-level snapshot.
5. Older documents retain historical/design value but cannot override newer source evidence.

## Remaining documentation audit

- Refresh the complete FEATURES_STATUS.md FEAT-V2 matrix against current source and tests.
- Audit API_DOCUMENTATION.md against every registered route, Pydantic schema and error contract.
- Audit DATABASE_SCHEMA.md against all eight migrations and SQLAlchemy metadata, including exact column/index/FK counts.
- Reconcile ML_DOCUMENTATION.md against current services, model manifests and persistence behavior.
- Update final testing reports only with exact commands/results from a documented verification session.

No unresolved design decision is silently changed. Where source does not prove a behavior, the documentation must say so.
