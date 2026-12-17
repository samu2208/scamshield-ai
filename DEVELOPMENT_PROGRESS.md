# Development progress

## Roadmap

1. Audit the reference and establish attribution and dataset scope.
2. Verify the Flask factory and health endpoint.
3. Build MySQL schema, migrations, authentication and role checks, then test persistence.
4. Train independent models with dataset provenance and held-out evaluation, then verify inference.
5. Add context-specific rules, automatic category triage and offline URL analysis.
6. Exercise the responsive scanner, result and dashboard flows.
7. Verify privacy, history, exports, moderation, admin and feedback workflows.
8. Run automated security-control checks, coverage and dependency audit.
9. Verify local availability and package Docker deployment and CI.
10. Document architecture, model results, reproducibility and interview material.

## Phase 1 — complete

Audited the public reference with `git clone --depth=1`, `git rev-parse HEAD`, tracked file inventory, source review, static asset comparisons and artifact checksums. Findings are in [reference-audit.md](docs/reference-audit.md). Independent Flask blueprints will share a scan service, MySQL will persist opt-in sanitized history, and training will run separately against documented datasets.
