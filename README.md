<img src="app/static/icons/shield.svg" width="64" height="64" alt="ScamShield AI logo">

# ScamShield AI

**Think Before You Trust.** · AI-powered digital scam detection and fraud intelligence

ScamShield AI helps job seekers, shoppers and digital-payment users review suspicious communications. It combines independent, locally trained classifiers with transparent safety rules. A scan explains the evidence and gives practical verification steps. Results are advisory.

![ScamShield AI landing page](screenshots/landing.png)

| Scanner | Analysis |
| --- | --- |
| SMS & WhatsApp | English spam classifier and scam warning patterns |
| Job offer | English recruitment fraud classifier and recruitment-specific warning patterns |
| Email phishing | English phishing classifier, sender/reply-to comparisons and pasted-header indicators |
| Suspicious URL | Offline hostname classifier and lexical rules. Submitted URLs stay offline |
| UPI & payments | Experimental rules for collect requests, cashbacks, refunds and PIN prompts |
| Quick scan | Experimental category rules and routing to a suitable detector when evidence supports it |

Guest scans are ephemeral. A signed-in user can opt in to saved redacted history, export CSV, download a PDF and give feedback. The dashboard aggregates actual saved scans. The community workflow publishes approved counts by category. Administrators manage moderation, educational articles and feedback without browsing users’ private history.

| Scan explanation | User dashboard |
| --- | --- |
| ![Scan result with model contributions](screenshots/scan-result.png) | ![Dashboard with charts derived from four synthetic demo submissions](screenshots/dashboard.png) |

[Mobile scanner screenshot](screenshots/mobile-scanner.png). The screenshots use synthetic examples submitted to the running application.

## Run it locally

For an existing installation with the local Docker MySQL container, open Docker Desktop, then run:

```sh
bash scripts/start-local.sh
```

The script starts the database, waits for its connection, applies migrations and starts Flask if it is not already serving the app. [Local database connection details](docs/deployment.md#existing-local-installation).

On a fresh machine, follow the [macOS and MySQL setup](docs/deployment.md#native-macos) to create a database and configure `.env`. Then, from the project directory:

```sh
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
flask --app run.py db upgrade
python -m ml.fetch_datasets --with-jobs --with-email
python -m ml.train_all --jobs ml/datasets/fake_job_postings.csv --emails ml/datasets/phishing_email.csv
flask --app run.py run --host 127.0.0.1 --port 5000
```

Open [127.0.0.1:5000](http://127.0.0.1:5000) and try **Scanners**. The optional job and email corpora are documented in [DATASETS.md](DATASETS.md). Docker Compose, a Gunicorn process, Alembic and an optional HTTPS proxy are covered in the [deployment guide](docs/deployment.md). Read [REST API v1](docs/api.md) for JSON workflows and examples.

| Environment variable | Purpose |
| --- | --- |
| `APP_ENV` | `development` for local HTTP, `production` for HTTPS deployment |
| `SECRET_KEY` | Strong shared key for sessions, CSRF and guest report tokens |
| `DATABASE_URL` | SQLAlchemy MySQL URL using the PyMySQL driver |
| `MODEL_DIRECTORY` | Directory of locally generated, checksum-verified artifacts |
| `MAX_CONTENT_LENGTH` | Maximum request size in bytes, default 65,536 |
| `RATELIMIT_STORAGE_URI` | In-memory for a single local process, Redis for production workers |
| `TRUSTED_HOSTS`, `TRUST_PROXY` | Accepted hostnames and explicit single-hop proxy trust |
| `LOG_LEVEL` | Application log level |

## Architecture

Python 3.13, Flask Blueprints, Jinja, HTML/CSS, vanilla JavaScript, Chart.js, Lucide, MySQL 8.4, SQLAlchemy, Alembic, PyMySQL, scikit-learn, pandas, NumPy, SciPy, Joblib and ReportLab. No GPU or external AI service is needed.

```mermaid
flowchart LR
    U[Web form or REST client] --> V[Validate and normalize]
    V --> R[Scanner rules]
    V --> M[Local ML inference]
    R --> E[Risk and explanation]
    M --> E
    T[Offline training and calibration] --> A[Versioned model artifacts]
    A --> M
    E --> P[Redacted result and PDF]
    E -->|Owner opts in| D[(MySQL)]
    D --> H[User dashboard and exports]
```

```mermaid
erDiagram
    USERS ||--o{ SCANS : owns
    MODEL_VERSIONS o|--o{ SCANS : identifies
    SCANS ||--o{ SCAN_INDICATORS : records
    SCANS ||--o{ FEEDBACK : receives
    USERS ||--o{ FEEDBACK : submits
    USERS ||--o{ SCAM_REPORTS : submits
    USERS o|--o{ SCAM_REPORTS : moderates
    USERS o|--o{ AUDIT_LOGS : may_link
    AWARENESS_ARTICLES {
        int id PK
        string slug UK
        boolean is_published
    }
```

Account and scan ownership are enforced through scoped queries and foreign keys. Model metadata is attached to saved scans through version records. Categories and trends come from MySQL queries, and timestamps are stored in UTC and shown in IST. Third-party code and datasets retain their own terms.

## Measured model performance

| Held-out task | Estimator | Test rows | Precision | Recall | F1 | Average precision |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| English SMS spam | Linear SVM | 1,028 | 0.944 | 0.944 | 0.944 | 0.976 |
| Offline URL phishing | Logistic regression | 9,260 | 0.873 | 0.637 | 0.737 | 0.816 |
| Recruitment fraud | Linear SVM | 3,250 | 0.649 | 0.439 | 0.524 | 0.526 |
| English email phishing | Linear SVM | 3,475 | 0.973 | 0.980 | 0.977 | 0.995 |

![Held-out metrics and reliability curves](ml/evaluation/benchmarks.png)

Training fits TF-IDF or the offline URL feature transformer on training rows only. A separate split fits a sigmoid to classifier margins, another chooses the threshold and algorithm, and a grouped final split measures performance. Individual contributions come from the input’s feature values times model weights, expressed in calibrated log-odds for linear models. A tree candidate can instead show the local change when an active feature is zeroed. [Reproduce the benchmarks](DATASETS.md) or inspect the [complete model reports](ml/evaluation).

The rule score caps the sum of matched indicator points at 100. An SMS spam estimate contributes up to 65 points. For the URL, job and email models, the validation-selected class threshold maps to 60 points. Values below and above that threshold are scaled linearly to the adjacent endpoints. The displayed score takes the higher model or rule score. Bands are low (0–29), moderate (30–59), high (60–79) and very high (80–100). The result displays the model estimate and its threshold separately. Test-set reliability and model-band rates are recorded in JSON. The combined triage bands have no field calibration.

## Verify

```sh
ruff check . && ruff format --check .
pytest --cov=app --cov-report=term-missing --cov-fail-under=80
flask --app run.py db check
python -m scripts.mysql_smoke
python -m ml.check_scenarios
pip-audit --no-deps -r requirements.txt
```

The pytest suite uses isolated SQLite databases and can use locally trained artifacts for model integration tests. The MySQL smoke script creates and removes its own synthetic accounts. The checks run in GitHub Actions after publication. [Development and verification record](DEVELOPMENT_PROGRESS.md).

## Privacy and limitations

- Passwords use Werkzeug scrypt hashing. Session controls include CSRF protection, Secure cookies on HTTPS, authorization checks, rate limits, input limits and a restrictive CSP.
- Scans save a preview only with consent. Redaction is heuristic and can miss personal information. Remove secrets and identifiers before submitting. The dashboard, scan files and PDFs are advisory and cannot confirm a real-world identity or transaction.
- SMS spam and URL phishing are dataset labels. The URL corpus has collection bias, job fraud recall is limited, and the email dataset may contain source-specific patterns. Calibration and precision can change on live traffic. The independent synthetic cases in [ml/evaluation](ml/evaluation) illustrate behavior without establishing live performance.
- Language evaluation is English. UPI and automatic category triage use rules. Feedback is reviewed separately and does not enter automated retraining.
- The [awareness centre](http://127.0.0.1:5000/awareness) links to official Indian resources. Report financial cyber fraud on 1930 and at the National Cyber Crime Reporting Portal. [Ministry of Home Affairs / I4C](https://mrm-ncrp.mha.gov.in/restoration/).

## Portfolio

[Resume and interview guide](docs/portfolio.md) · [Originality comparison](ORIGINALITY.md) · [Reference audit](docs/reference-audit.md) · [Attribution](ATTRIBUTION.md) · [MIT license](LICENSE) · [Changelog](CHANGELOG.md)
