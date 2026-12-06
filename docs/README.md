# NEXORA Documentation Hub

This directory is the entry point for the technical, operational, academic-submission, and developer documentation for **NEXORA — AI-Powered Retail Management & Intelligence System**.

> **Documentation baseline:** GitHub `main` at `678e7277ea771d909ad955a0480ca6ade0c45d26` (checked 7 December 2026). Documentation changes are being prepared on `docs/submission-documentation-refresh`; they are not merged into `main` until the pull request is manually approved.

## Read this first

| Order | Document | Why read it |
|---:|---|---|
| 1 | [Project Overview](PROJECT_OVERVIEW.md) | What NEXORA is, why it exists, and its main capabilities |
| 2 | [Master Technical Blueprint](NEXORA_MASTER_TECHNICAL_BLUEPRINT.md) | The end-to-end architecture, components, data flows, modules, database, APIs, ML, setup, and reconstruction map |
| 3 | [Application Functionality & System Workflow Guide](NEXORA%20%E2%80%94%20Application%20Functionality%20%26%20System%20Workflow%20Guide.md) | How users operate the system and how workflows cross modules |
| 4 | [Feature Status Registry](FEATURES_STATUS.md) | Evidence-based status of M01–M18 and SYS-01–SYS-04 |
| 5 | [API Documentation](API_DOCUMENTATION.md) | FastAPI routes, contracts, request provenance, and frontend connections |
| 6 | [Database Schema](DATABASE_SCHEMA.md) | MySQL tables, columns, keys, constraints, relationships, and migrations |
| 7 | [ML Documentation](ML_DOCUMENTATION.md) | UCI data, preprocessing, features, model artifacts, evaluation, inference, and experimental isolation |
| 8 | [Technical Decisions](TECHNICAL_DECISIONS.md) | Architectural decisions, constraints, and their rationale |
| 9 | [Development Roadmap](DEVELOPMENT_ROADMAP.md) | Completed capabilities, verification gaps, technical debt, and recommended next work |
| 10 | [Submission Presentation Guide](SUBMISSION_PRESENTATION_GUIDE.md) | A presentation-ready explanation, demo sequence, and likely questions |

## Authoritative technical references

- [API reference](API_DOCUMENTATION.md)
- [Database schema specification](DATABASE_SCHEMA.md)
- [ML architecture and model documentation](ML_DOCUMENTATION.md)
- [Detailed technical blueprint](NEXORA%20%E2%80%94%20Technical%20Blueprint%20v1.0.md)
- [Feature status registry](FEATURES_STATUS.md)
- [Technical decisions / ADRs](TECHNICAL_DECISIONS.md)
- [M18 MySQL acceptance evidence](M18_MYSQL_ACCEPTANCE_TEST.md)
- [Documentation conflict register](DOCUMENTATION_CONFLICT_REGISTER.md)

## Supporting packs

- [Final project documentation](final/README.md)
- [Viva and learning pack](viva/README.md)
- [Postman demonstration guides](postman/NEXORA_Postman_Demonstration_Guide.md)
- [Developer integration guide](DEVELOPER_INTEGRATION_GUIDE.md)
- [Frontend development standards](FRONTEND_DEVELOPMENT_STANDARDS.md)

## Source-of-truth and evidence policy

1. Current code on the documented Git commit is the source of truth for implemented behavior.
2. Alembic migrations and SQLAlchemy models are the source of truth for the operational relational schema.
3. FastAPI routers and Pydantic schemas are the source of truth for API contracts.
4. Frontend routes, components, hooks, and API clients are the source of truth for visible UI behavior.
5. Tests and recorded runtime checks support claims only within their actual scope.
6. Approved architecture documents define intended constraints and excluded capabilities, but a planned design is not automatically implemented.
7. Conflicts are recorded in the [Documentation Conflict Register](DOCUMENTATION_CONFLICT_REGISTER.md), rather than silently reconciled.

## Important safety boundaries

- The four NEXORA workspace profiles are operational UI/provenance contexts, not proof of authenticated identity or server-enforced role-based access control.
- The historical UCI Online Retail II dataset (GBP, 2009–2011) remains distinct from operational MySQL records (INR).
- The PIT JSON and four production `.joblib` models are protected ML assets; do not regenerate or overwrite them as part of documentation work.
- Standard demo initialization is distinct from optional intelligence seeds and from the full UCI historical transaction importer.
- Destructive integration tests must use the isolated test database, never the populated application database.
- M18's MySQL concurrency acceptance test has a recorded passing result on isolated MySQL 8.0.46 / InnoDB; see its acceptance document for exact scope.

## Document maintenance

Every document that describes implementation must state its verification baseline and distinguish:
- implemented and verified,
- implemented with bounded verification gaps,
- partial,
- planned,
- experimental,
- excluded.

Never describe empty optional intelligence tables as missing implementation without checking their intended population path. Never describe a future roadmap item as an existing feature.
