# Originality

Reference: [Fake Job Posting Detection System](https://github.com/krishgoswami1709-lab/fake-job-posting-detection/tree/e65a0788737dd9f9ff7beaa6e92ab0d664f434a2) by krishgoswami1709-lab, commit `e65a0788737dd9f9ff7beaa6e92ab0d664f434a2`. The [reference audit](docs/reference-audit.md) records the licensing and benchmark findings.

ScamShield preserves the high-level ideas of job-posting analysis, text classification and explainable alerts. Its source, design, evaluation and data architecture were authored independently. The reference source files, interface assets and serialized models are excluded.

| Capability | Reference | ScamShield AI |
| --- | --- | --- |
| User workflow | Single job form and result gauge | Six scanner entry points, opt-in history, reports and feedback |
| Runtime | Single Flask module and a static browser fallback | App factory, Flask blueprints, shared validated inference, Jinja UI and versioned APIs |
| Data model | JSON reports and serialized artifacts | Eight relational entities with MySQL ownership, cascading deletes, audit and moderation |
| Evidence | Static factors and global feature weights | Local calibrated log-odds contributions, versioned evidence and transparent rule points |
| Model evaluation | Random stratified row split with full-corpus transformation | Grouped final holdout and separate training, calibration and selection splits |
| Model scope | Job postings | Independent SMS, offline URL, job and email models, with experimental UPI and automatic routing rules |
| Deployment | Flask and static GitHub Pages | Native macOS/MySQL, Docker services, optional HTTPS proxy and CI |
| Safety and privacy | No accounts or stored user records | Redacted opt-in persistence, owner checks, CSRF, rate limiting, security headers and private-by-default moderation |
| Community | None | Anonymous approved counts, administrative review and official Indian awareness links |

The [benchmark reports](ml/evaluation), [test suite](tests), [MySQL smoke test](scripts/mysql_smoke.py), [screenshots](screenshots) and [development record](DEVELOPMENT_PROGRESS.md) provide implementation evidence. [ATTRIBUTION.md](ATTRIBUTION.md) covers third-party assets and datasets. This comparison uses feature scope and architecture rather than a line-count percentage.
