# Dataset provenance and preparation

Raw datasets and Joblib artifacts are local and ignored by Git. The aggregate reports in [ml/evaluation](ml/evaluation) list source and artifact SHA-256, counts, class distribution, discarded duplicates, quantiles, split sizes, fitted software versions and held-out metrics.

| Scanner | Data and rights | Label mapping | Raw size |
| --- | --- | --- | --- |
| SMS & WhatsApp | Almeida and Gómez Hidalgo, [UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection), CC BY 4.0 | `ham → 0`, `spam → 1` | 5,574 labeled SMS |
| URL | Prasad and Chandra, [UCI PhiUSIIL Phishing URL (Website)](https://archive.ics.uci.edu/dataset/967/phiusil-phishing-url-dataset), CC BY 4.0 | `1 → 0` legitimate, `0 → 1` phishing | 235,795 labeled URLs |
| Job | Vidros, Kolias, Kambourakis and Akoglu, [EMSCAD research release](https://doi.org/10.3390/fi9010006), via a [commit-pinned Hugging Face mirror](https://huggingface.co/datasets/victor/real-or-fake-fake-jobposting-prediction/tree/a751f55136a26da3c36e26aa207a9e187ca24b45) marked CC0 by its uploader | `fraudulent = 1`, legitimate = 0 | 17,880 postings |
| Email | [English Phishing Email Dataset mirror](https://huggingface.co/datasets/zefang-liu/phishing-email-dataset/tree/34085a032c123ca237f314a01a67909cdea35e34), marked LGPL-3.0 by its uploader. The [upstream Kaggle release is credited by the mirror](https://huggingface.co/datasets/zefang-liu/phishing-email-dataset) | `Safe Email → 0`, `Phishing Email → 1` | 18,650 rows, including 16 without text |

The authors of EMSCAD released it as a research testbed. Independent training and benchmarks in this project use it locally for that purpose. The mirror’s metadata does not establish rights to redistribute every original job posting or email. The default container training command downloads the two UCI archives. The job and email research runs are opt-in, and neither corpus nor model weights are redistributed here.

## Reproduce the inputs and benchmarks

From the project directory and an activated virtual environment:

```sh
python -m ml.fetch_datasets
python -m ml.train_all
python -m ml.fetch_datasets --with-jobs --with-email
python -m ml.train_all --only job --jobs ml/datasets/fake_job_postings.csv
python -m ml.train_all --only email --emails ml/datasets/phishing_email.csv
python -m ml.plot_evaluation
```

`ml.fetch_datasets` downloads fixed publisher or pinned mirror URLs and compares each file against the recorded SHA-256. It treats downloads as training data. No submitted URL is contacted during analysis or training. Use `--output` and `--evaluation` on `ml.train_all` to isolate alternative runs.

## Feature and split policy

- Text uses Unicode NFKC, masks common credentials, contact identifiers, URLs and long digit sequences, lowercases and normalizes whitespace. The classifier sees sparse word unigram and bigram TF-IDF. Job model inputs are title, description and requirements only. Email input combines subject and body at inference, with sender and header checks handled separately.
- Rows with missing text or unknown labels are removed. Normalized exact duplicates are collapsed, and identical records with conflicting labels are discarded. SMS/email use the first eight normalized tokens as a template-group approximation. Job ads use that prefix from the description, with a fallback for missing descriptions. Near-duplicates with a changed prefix can remain.
- URL training samples up to 45,000 valid records with seed 42, strips protocol and leading `www.` for deduplication, and groups by approximate base domain or IP. The source corpus used `www` in all benign URLs and contained no benign examples with a non-root path. The final model uses hostname-derived features and excludes protocol, `www`, path, query, raw hostname terms, and all supplied page-content variables. Some collection bias can persist in the remaining features. Path and query patterns can still contribute to the separately identified offline rules.
- The first group split withholds about 20% of groups for final testing. Two more holdouts within development data supply sigmoid calibration and model selection. Class prevalence helps choose between candidate group splits. The pipeline fits feature transformation on training rows only. Validation F1 determines the class threshold, with preference for a linear estimator within 0.03 of the best validation F1. Each report evaluates the selected estimator once on the held-out groups.
- The classifiers compare logistic regression, Linear SVM and either multinomial Naive Bayes for text or random forest for URLs. Reliability curves and the Brier score are measured on the test split. They describe these corpora and class mixes.

## Scope

- SMS estimates spam, which includes unsolicited promotions. WhatsApp and contemporary Indian scams have no independent field benchmark in this release.
- EMSCAD comes from postings collected in 2012–2014 with a small fraud class. The job classifier misses a substantial share of fraudulent ads even within the dataset.
- The email release documents aggregate labels but lacks source and time groups in the training CSV. Strong in-corpus performance may reflect collection patterns. No claim is made about new campaigns or attachments.
- UPI and automatic routing use English experimental rules. No evaluated Hindi, Gujarati or Hinglish classifier is claimed. Sanity-check messages are synthetic and separate from training and holdout evaluation.
