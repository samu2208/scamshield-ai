# Reference audit

Reference: [Fake Job Posting Detection System](https://github.com/krishgoswami1709-lab/fake-job-posting-detection/tree/e65a0788737dd9f9ff7beaa6e92ab0d664f434a2), commit `e65a0788737dd9f9ff7beaa6e92ab0d664f434a2`. [Original Pages URL](https://krishgoswami1709-lab.github.io/fake-job-posting-detection/) could not be fetched through web research. The deployed fallback source was inspected in the checkout.

The tracked tree contains five Python sources, a single-page frontend mirrored in `static/`, JSON metrics, and five Joblib files. The root and static copies of HTML, CSS and JavaScript match byte-for-byte. The models were inventoried by file type and SHA-256 only. The tracked tree contains no dataset, test suite, dependency lockfile, or copyright/license notice. The README states MIT. ScamShield uses an independent implementation and neither bundles nor loads the reference files.

| Component | Findings |
|---|---|
| `download_data.py` | Tries three raw mirrors and falls back to generating 17,880 rows from a small set of label-specific templates, with class-conditional metadata. Saved metrics report 865 positives, matching the generator's count. No source manifest or input checksum ties the shipped report to a specific CSV. |
| `eda_and_preprocessing.py` | Joins text fields, strips URLs and non-ASCII letters, derives missingness and density features, and writes a processed CSV and EDA report. |
| `train_models.py` | Stratified 80/20 row split. The main TF-IDF vocabulary and IDF, scaler and categorical encoder are fitted across all rows before splitting their outputs. The same holdout is used to choose among seven classifiers. Row-level splitting allows repeated template text across partitions. |
| `predict_system.py` | Loads five Joblib objects, reconstructs features and presents class scores as probability and confidence. A sigmoid fallback supplies percentages without fitted calibration. |
| `app.py` | One Flask module, static assets, two API endpoints, global loading, request exceptions reflected back to clients. No accounts, relational database or persistence. |
| HTML / CSS / JavaScript | Single-purpose risk gauge and results dashboard. Static frontend uses hand-weighted scores when API calls fail. An uppercase check follows lowercasing, so it never contributes in that fallback. |
| Dependencies | Flask, pandas, NumPy, SciPy, scikit-learn, Joblib, NLTK, Matplotlib and Seaborn with minimum versions only. Original binaries were intentionally excluded from runtime compatibility testing. |

The reported perfect scores are explainable by strong template and metadata separation, and the full-corpus preprocessing and holdout reuse prevent interpreting them as independent estimates of field performance. The audit establishes these mechanisms from source and does not infer the exact training input from the scores alone.
