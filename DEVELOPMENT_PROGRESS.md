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

## Phases 2–10 — implementation and verification

| Phase | Deliverables | Commands and observed results |
| --- | --- | --- |
| 2. Foundation | Flask factory, environment settings, Blueprint structure, health and error handling | Created a Python 3.13.5 virtual environment. Initial `pytest tests/test_foundation.py` passed. |
| 3. Data and accounts | Eight SQLAlchemy tables, initial Alembic revision, signup/login/logout, profile and CLI administrator | `flask --app run.py db upgrade` succeeded on SQLite fixtures and MySQL 8.4.13. `flask --app run.py db check` found no schema drift on MySQL. |
| 4. Core ML | Checksum-pinned UCI and EMSCAD imports, independently trained English SMS and recruitment models | `python -m ml.fetch_datasets` and `python -m ml.train_all` produced local artifacts. With final normalization, SMS test F1 reached 0.944 and recruitment test F1 reached 0.524. |
| 5. Additional detection | English email and offline hostname classifiers, category routing and UPI rules, model explanations | Trained the email model from the licensed mirror for local research. Email F1 reached 0.977. The revised URL model reached 0.737 after exclusion of source-specific URL formatting. `python -m ml.check_scenarios` ran nine independent synthetic examples. |
| 6. Frontend | Responsive HTML with scanner workspace, accessible result forms, dashboard charts and themes | Checked vanilla JS with `node --check`. The Chromium smoke workflow passed at 1440 × 1024 and 390 × 844. It exercised registration, login, scans, PDF download, Chart.js and theme changes. [Browser captures](screenshots) use synthetic submissions. |
| 7. User and admin features | History, PDF/CSV, moderation, feedback, awareness, API and account removal | `python -m scripts.mysql_smoke` passed on MySQL 8.4.13, including persistence, owner isolation, moderation, PDF and cascading deletion. |
| 8. Security and testing | CSRF, rate limiting, role/owner requirements, redaction and trusted-artifact checks | `pytest -q --cov=app --cov-report=term --cov-fail-under=80` passed 55 tests at 89.70% application coverage. Ruff lint and formatting checks passed. Updating the virtual environment to pip 26.3.1 resolved installer advisories. The repeat dependency audit reported no known vulnerabilities. |
| 9. Deployment | Dockerfile, Compose, Gunicorn, Redis, HTTPS override and GitHub Actions | Native Flask and MySQL were verified. Compose configuration was checked. The full container build hit an input/output error during dependency installation. After recovering host storage and restarting Docker, the retry failed writing Docker BuildKit’s overlay metadata database. CI includes a separate clean-runner build and health check. No hosted deployment was authorized or attempted. |
| 10. Portfolio | README, ER and architecture diagrams, actual screenshots, dataset/model evidence and interview guide | Cross-checked documentation against measured results and route names. Raw corpora, secrets and Joblib weights remain outside version control. |

## Decisions and follow-up

- MySQL is the configured application database. SQLite is confined to automated tests and the isolated browser smoke instance used while Docker recovered.
- The original code and artifacts were excluded after the reference audit. Training uses independent source datasets and newly fitted models. The Python and scikit-learn versions were pinned to the versions verified in the local environment.
- Automatic routing and UPI use experimental rules. Suitable labeled Indian training data was unavailable for those tasks. Job and email research corpora and weights are local only. The SMS, URL and email benchmarks do not establish performance on current Indian incidents.
- The Docker build remains to be verified on a healthy Docker backend. The two larger optional CSVs were removed after training to reclaim disk space. The benchmark reports retain their checksums, and the fetch helper can download them again.
- Commits are local. GitHub publication and GitHub-hosted CI require repository authorization.

## 2026-12-18 — local installation follow-up

- Restored the existing MySQL 8.4.13 container after Docker Desktop became available. Applied migrations, verified no schema drift and reran the MySQL workflow successfully.
- Added `bash scripts/start-local.sh` for the existing local installation. Verified that it started the database, waited for its connection, applied migrations and detected the running Flask service. Documented the Workbench connection and administrator setup.
- Reran all 55 tests with 89.70% application coverage. Ruff checks passed. Verified Gunicorn on an isolated loopback port with the native MySQL database and all four model artifacts.
- Corrected the accessible feedback dropdown name, then successfully completed the desktop/mobile browser test against MySQL, including feedback submission.
- Full Compose image verification remains pending. The host had approximately 710 MiB available during the follow-up, and previous builds exhausted Docker storage and interrupted MySQL. The existing database and native app remain operational.
