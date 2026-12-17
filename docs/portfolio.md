# Portfolio and interview preparation

## Resume

- Built ScamShield AI with Flask, MySQL and scikit-learn, implementing six scanner workflows with explainable risk scoring, versioned models and private scan history.
- Trained four supervised classifiers with grouped holdouts and separate calibration and validation splits. Measured 0.944 F1 for SMS spam on 1,028 held-out messages.
- Implemented scoped authorization, password hashing, CSRF and rate limiting, then tested account isolation, moderation, PDF/CSV export and the MySQL workflow.

## GitHub description

ScamShield AI reviews suspicious messages, job offers, emails, UPI requests and links with explainable ML and safety rules. Built with Flask, MySQL and scikit-learn.

## LinkedIn project description

I built ScamShield AI to help people review suspicious digital communications before replying, sharing information or approving a payment. The project combines separately trained SMS, URL, job and email classifiers with India-focused warning rules. Flask and MySQL support opt-in history, privacy controls, analytics, PDF and CSV exports, and a moderated community reporting flow.

The evaluation uses grouped held-out data and a separate calibration split. The SMS model achieved 0.944 test F1. The job model achieved 0.524 F1, which gave me a concrete example of why to report precision and recall on an imbalanced problem. I also found and removed collection-specific URL formatting cues that made the initial benchmark appear better than it was.

## Two-minute explanation

ScamShield AI is a Flask and MySQL application that reviews suspicious digital communications. It supports guest scans and authenticated scans. An authenticated user can explicitly save a redacted result, then download it, see activity over time or delete it.

I trained different supervised models for different labels. The SMS model estimates spam. The URL model reads URL text offline. The job and email models use the text of those communications. I grouped likely duplicate templates or related domains before splitting. I fit preprocessing on training data, calibrated classifier scores on a second split, selected the threshold on validation data and calculated final metrics on unseen groups.

The UI explains warning rules and shows which features raised or lowered the model signal for the current input. That made the result understandable when a rule and the model disagree. The application uses owner-scoped database queries and only stores scans after consent. I also exercised the main flows against MySQL, including registration, saved scans, exports, moderation and deletion.

## Five-minute demo

1. **0:00–0:45** Open the landing page. Start a guest scan and point out that the scanner needs only the submitted text. Use the independent synthetic case “Approve this collect request immediately to receive your refund.”
2. **0:45–1:30** Show the UPI warning breakdown and download an ephemeral PDF. Explain what the collect flow would authorize and where the project obtains official reporting guidance.
3. **1:30–2:20** Sign in to a demo account. Scan an English SMS with save enabled. Compare the model score, contributing terms and rule indicators.
4. **2:20–3:10** Open the dashboard and history. Filter dates in IST, export CSV and explain the MySQL ownership key and redaction step.
5. **3:10–4:05** Submit a synthetic community report. Use a separate administrator session to approve it. Show that the public view exposes only a category count.
6. **4:05–5:00** Walk through the training splits and metrics. Show why the URL model lost apparent performance after removing source-dependent formatting. Explain where the job classifier still misses fraud and why regulatory or banking decisions need independent verification.

## Interview questions and concise answers

**What makes the model genuine?** It learns from labeled corpora by fitting scikit-learn models. A trained artifact with a checksum and version produces the estimate, while rules supply a separate point contribution.

**Why TF-IDF and Linear SVM?** TF-IDF is sparse, inexpensive and easy to explain. Linear SVM worked well on held-out text, and its per-input feature values support signed explanations after sigmoid calibration.

**How did you stop leakage?** I grouped likely duplicate texts or URL domains, fitted transformation on training data, and kept calibration, validation and final test groups distinct. I excluded source-dependent URL shapes that dominated the initial model.

**How should I interpret the 0.524 job F1?** It is the positive-class F1 on the grouped EMSCAD holdout. The model recovers about 44% of labeled frauds there. Historic class imbalance and changing job scams limit generalization.

**How did you calculate risk?** I take the larger of capped rule points and the documented model-to-score transformation. The model estimates a dataset label, while the risk score prioritizes review.

**How do you keep user data separate?** Every private query includes the authenticated user’s ID. Foreign keys delete dependent records on scan or account deletion. Guests get no persistent scan row.

**How would you improve the models?** Obtain purpose-labeled Indian data with source and time metadata, separate campaigns into held-out groups, measure drift and decide operating thresholds with explicit costs. After review, compare a candidate model on frozen evaluation data before activation.

**How does the URL scanner avoid contacting untrusted sites?** It parses input locally and computes lexical features from the URL and hostname. The inference path has no HTTP, DNS or page retrieval step.

**What makes feedback different from training labels?** Feedback combines user observations with uncertain ground truth. Review records for errors and candidate examples, confirm labels and permissions separately, and only then consider a new documented training corpus.
