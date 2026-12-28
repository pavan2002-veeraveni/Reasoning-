# Documentation Index

Complete technical documentation for the **Topic 3 — Reasoning in Code Assessment Console**.

| Document | Contents |
| :--- | :--- |
| **[Complete Application Report](COMPLETE_APPLICATION_REPORT.md)** | Full end-to-end report covering planning, architecture, implementation, RBAC, execution guide, test/benchmark results, CI/CD, live Vercel deployment, issues fixed, and revision history. |
| **[System Design](system-design.md)** | High-level architecture, component responsibilities, async sequence & state diagrams, deployment topology, design trade-offs, and known limitations. |
| **[Implementation Guide](implementation.md)** | Codebase layout, backend core modules, the 5 reasoning algorithms, `GuardedProviderClient`, allowlisted tools, frontend structure, CLI usage, and offline test suite. |
| **[API Design Reference](api-design.md)** | Complete `/api/v1/*` REST contract, request/response schemas, validation caps, polling rules, task result payloads, and error code mapping. |
| **[Database Schema & Migrations](database-schema.md)** | ER diagram, `runs` / `trace_events` / `provider_configs` column and index specs, repository layer, and Alembic migration details for PostgreSQL 16 and SQLite. |
| **[Security & Guardrails](security-and-guardrails.md)** | Hard guardrail caps, output quarantine, AST calculator sandboxing, secret redaction, prompt hashing, container/Nginx hardening, and CI secret hygiene. |
| **[Deployment & CI/CD Pipeline](deployment-and-cicd.md)** | Local dev setup, Docker Compose deployment, environment variable reference, unified GitHub Actions workflow (`ci-cd.yml`), and troubleshooting guide. |

## Related Repository Files

- [Project README](../README.md) — overview, observed benchmark results, and reflection.
- [Demo Script](../DEMO_SCRIPT.md) — walkthrough guide for recorded demonstrations.
- [CI/CD Workflow](../.github/workflows/ci-cd.yml) — single end-to-end GitHub Actions pipeline.
- [Docker Compose](../docker-compose.yml) — full-stack PostgreSQL 16 + FastAPI + Nginx definition.
- [Committed Trace Evidence](../traces/) — 5 sanitized JSON trace samples covering happy paths, vote spread, ReAct tools, guardrail failures, and the 20-item benchmark.
