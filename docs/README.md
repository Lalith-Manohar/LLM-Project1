# NEXORA Documentation Hub

**Project:** NEXORA — AI-Powered Retail Management & Intelligence System  
**Repository:** Lalith-Manohar/LLM-Project1  
**Source baseline:** main at eca18aff4c436fa81868a45d9786e1a97196da0c (7 December 2026)  
**Refresh branch:** docs/nexora-submission-refresh

> The new submission documents are prepared against the source baseline above and do not alter application code. Several existing documents contain historical status snapshots; consult the reconciliation register before relying on older implementation claims.

## Start here

1. [Project Overview](PROJECT_OVERVIEW.md) — purpose, scope and architecture.
2. [Master Technical Blueprint](NEXORA_MASTER_TECHNICAL_BLUEPRINT.md) — architecture, modules, data, APIs, ML, setup, verification and reconstruction.
3. [Application Functionality & System Workflow Guide](NEXORA%20%E2%80%94%20Application%20Functionality%20%26%20System%20Workflow%20Guide.md) — user journeys and cross-module workflows.
4. [Implementation Status Reconciliation](IMPLEMENTATION_STATUS_RECONCILIATION.md) — current module snapshot and verification qualifications.
5. [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md) — stale or contradictory claims and their resolution.
6. [API Documentation](API_DOCUMENTATION.md) — detailed endpoint specification; check current source for endpoint status.
7. [Database Schema](DATABASE_SCHEMA.md) — detailed relational design; migrations and ORM models are authoritative.
8. [ML Documentation](ML_DOCUMENTATION.md) — data, feature engineering, models and inference.
9. [Development Roadmap](DEVELOPMENT_ROADMAP.md) — remaining work and verification priorities.
10. [Submission Presentation Guide](SUBMISSION_PRESENTATION_GUIDE.md) — project narrative, demo sequence and likely questions.

## Supporting references

- [M18 MySQL acceptance evidence](M18_MYSQL_ACCEPTANCE_TEST.md)
- [Developer integration guide](DEVELOPER_INTEGRATION_GUIDE.md)
- [Frontend development standards](FRONTEND_DEVELOPMENT_STANDARDS.md)
- [Final documentation pack](final/README.md)
- [Viva and learning pack](viva/README.md)
- [Postman demonstration guide](postman/NEXORA_Postman_Demonstration_Guide.md)

## Source-of-truth hierarchy

1. Current source code at the documented commit.
2. Alembic migrations and SQLAlchemy models for database structure.
3. Tests and runtime acceptance evidence, limited to the exact behavior exercised.
4. Current root README and implementation reconciliation.
5. Older architecture/specification documents for design rationale, not proof of current implementation.

## Evidence vocabulary

- **Implemented:** application code exists and is wired into the app.
- **Tested:** a named automated test passed; this is not automatically live-runtime verification.
- **Runtime verified:** a named runtime/database/browser check was observed.
- **Partially verified:** implementation exists but an integration, concurrency, environment or E2E path remains unverified.
- **Planned:** not yet implemented.
- **Experimental:** isolated research path, not part of the production baseline.
- **Excluded:** outside approved project scope.

## Safety and data integrity

- Workspace selection and demo-user provenance are not password authentication, JWT sessions or comprehensive server-side RBAC.
- UCI Online Retail II historical data is a distinct GBP-denominated 2009–2011 analytical source. Do not silently mix it with current operational INR transactions.
- Do not regenerate, overwrite or retrain protected production ML artifacts as part of documentation work.
- Standard demo initialization is distinct from optional intelligence seeds and any full historical UCI import.
- Destructive tests belong only on an isolated disposable test database. Never reset or run destructive tests against the populated application database.
- Never commit credentials, secrets, personal data or database dumps.

## Maintenance

Record the source commit for every material update, distinguish implementation from verification, update the conflict register when correcting historical claims, and do not present roadmap items as existing features.
