"""Train from documented datasets and write a checksum manifest for local inference."""

import argparse
import hashlib
import json
import platform
import re
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from app.services.privacy import model_text
from app.services.url_features import group_domain, model_url_features, parse_url

SEED = 42
ROOT = Path(__file__).resolve().parent
REFERENCES = {
    "message": "UCI SMS Spam Collection, DOI 10.24432/C5CC84",
    "url": "UCI PhiUSIIL Phishing URL (Website), dataset 967",
    "email": "Phishing Email Dataset, zefang-liu mirror, pinned revision 34085a0",
    "job": "Employment Scam Aegean Dataset, Vidros et al. (2017), DOI 10.3390/fi9010006",
}
TARGETS = {
    "message": "spam",
    "url": "phishing",
    "job": "fraudulent recruitment",
    "email": "phishing email",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def text_groups(text):
    # Collapse punctuation, identifiers and minor tail changes before grouping.
    words = re.findall(r"\w+", text)
    return " ".join(words[:8]) or text


def read_dataset(kind, path, url_limit):
    if kind == "message":
        with ZipFile(path) as archive, archive.open("SMSSpamCollection") as source:
            lines = (line.decode("utf-8-sig").rstrip("\r\n").split("\t", 1) for line in source)
            raw = pd.DataFrame(lines, columns=["label", "text"])
        raw["label"] = raw["label"].map({"ham": 0, "spam": 1})
    elif kind == "url":
        with ZipFile(path) as archive, archive.open("PhiUSIIL_Phishing_URL_Dataset.csv") as source:
            raw = pd.read_csv(source, usecols=["URL", "label"], encoding="utf-8-sig")
        raw = raw.rename(columns={"URL": "text"})
        raw["label"] = raw["label"].map({1: 0, 0: 1})
    elif kind == "email":
        raw = pd.read_csv(path, usecols=["Email Text", "Email Type"])
        raw = raw.rename(columns={"Email Text": "text", "Email Type": "label"})
        raw["label"] = raw["label"].map({"Safe Email": 0, "Phishing Email": 1})
    else:
        raw = pd.read_csv(path, usecols=["title", "description", "requirements", "fraudulent"])
        raw["text"] = raw[["title", "description", "requirements"]].fillna("").agg(" ".join, axis=1)
        raw["label"] = raw["fraudulent"].map({0: 0, 1: 1})
    eda = {
        "raw_rows": len(raw),
        "missing_text_or_label": int(raw[["text", "label"]].isna().any(axis=1).sum()),
        "raw_labels": {str(k): int(v) for k, v in raw["label"].value_counts().items()},
        "source_sha256": sha256(path),
    }
    selected = ["text", "label"] + (["description"] if kind == "job" else [])
    frame = raw[selected].dropna(subset=["text", "label"]).copy()
    frame["label"] = frame["label"].astype(int)
    if kind == "url":
        frame["text"] = frame["text"].str.strip()
        frame["key"] = frame["text"].str.replace(r"^https?://(?:www\.)?", "", regex=True).str.rstrip("/")
        eda["raw_url_www_fraction"] = {
            str(label): values.str.contains(r"://www\.").mean()
            for label, values in frame.groupby("label")["text"]
        }
        eda["raw_url_nonroot_path_fraction"] = {
            str(label): values.str.contains(r"://[^/]+/.").mean()
            for label, values in frame.groupby("label")["text"]
        }
        frame["group"] = frame["text"].map(url_group)
        eda["invalid_urls"] = int(frame["group"].isna().sum())
        frame = frame.dropna()
    else:
        frame["text"] = frame["text"].map(model_text)
        frame = frame[frame["text"].str.len() > 0].copy()
        group_text = frame["description"].fillna("").map(model_text) if kind == "job" else frame["text"]
        frame["group"] = group_text.where(group_text.str.len() > 0, frame["text"]).map(text_groups)
    clean_count = len(frame)
    dedupe_key = "key" if kind == "url" else "text"
    conflicts = frame.groupby(dedupe_key)["label"].transform("nunique") > 1
    frame = frame[~conflicts].drop_duplicates(dedupe_key)
    eda["conflicting_rows"] = int(conflicts.sum())
    eda["exact_duplicates_removed"] = clean_count - len(frame) - int(conflicts.sum())
    if kind == "url" and len(frame) > url_limit:
        frame = frame.sample(url_limit, random_state=SEED)
    eda["used_rows"] = len(frame)
    eda["used_labels"] = {str(k): int(v) for k, v in frame["label"].value_counts().items()}
    eda["text_length_quantiles"] = {
        str(k): float(v)
        for k, v in frame["text"].str.len().quantile([0, 0.25, 0.5, 0.75, 0.95, 1]).items()
    }
    return frame.reset_index(drop=True), eda


def url_group(value):
    try:
        _, host, is_ip = parse_url(value)
    except ValueError:
        return None
    return host if is_ip else group_domain(host)


def group_split(frame, ratios, seed):
    splitter = GroupShuffleSplit(n_splits=40, test_size=ratios, random_state=seed)
    prevalence = frame["label"].mean()

    def imbalance(split):
        train, holdout = (frame.iloc[indices]["label"] for indices in split)
        if train.nunique() < 2 or holdout.nunique() < 2:
            return float("inf")
        return abs(train.mean() - prevalence) + abs(holdout.mean() - prevalence)

    train, holdout = min(splitter.split(frame, groups=frame["group"]), key=imbalance)
    if not np.isfinite(imbalance((train, holdout))):
        raise ValueError("The dataset needs several groups of each class.")
    return frame.iloc[train], frame.iloc[holdout]


def metrics(labels, probability, threshold):
    predicted = probability >= threshold
    tn, fp, fn, tp = confusion_matrix(labels, predicted, labels=[0, 1]).ravel().tolist()
    return {
        "accuracy": accuracy_score(labels, predicted),
        "precision": precision_score(labels, predicted, zero_division=0),
        "recall": recall_score(labels, predicted, zero_division=0),
        "f1": f1_score(labels, predicted, zero_division=0),
        "macro_f1": f1_score(labels, predicted, average="macro"),
        "roc_auc": roc_auc_score(labels, probability),
        "average_precision": average_precision_score(labels, probability),
        "brier": brier_score_loss(labels, probability),
        "false_positive_rate": fp / (fp + tn),
        "false_negative_rate": fn / (fn + tp),
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def margins(estimator, values):
    if hasattr(estimator, "decision_function"):
        return np.asarray(estimator.decision_function(values)).reshape(-1, 1)
    probability = estimator.predict_proba(values)[:, 1].clip(1e-6, 1 - 1e-6)
    return np.log(probability / (1 - probability)).reshape(-1, 1)


def fit_model(kind, frame, eda, output, evaluation):
    development, test = group_split(frame, 0.20, SEED)
    training_calibration, validation = group_split(development, 0.20, SEED + 1)
    train, calibration = group_split(training_calibration, 0.25, SEED + 2)
    splits = {"train": train, "calibration": calibration, "validation": validation, "test": test}
    if kind == "url":
        transformer = Pipeline(
            [("dictionary", DictVectorizer()), ("scale", StandardScaler(with_mean=False))]
        )
        values = {name: data["text"].map(model_url_features).tolist() for name, data in splits.items()}
        alternatives = {
            "Random forest": RandomForestClassifier(
                n_estimators=100, max_depth=14, min_samples_leaf=5, n_jobs=3, random_state=SEED
            )
        }
    else:
        transformer = TfidfVectorizer(
            ngram_range=(1, 2), min_df=2, max_features=25000, sublinear_tf=True
        )
        values = {name: data["text"].tolist() for name, data in splits.items()}
        alternatives = {"Multinomial naive Bayes": MultinomialNB(alpha=0.2)}
    logistic = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=SEED)
    candidates = {
        "Logistic regression": logistic,
        "Linear SVM": LinearSVC(random_state=SEED),
        **alternatives,
    }
    matrix = {"train": transformer.fit_transform(values["train"])}
    matrix.update(
        {name: transformer.transform(values[name]) for name in ("calibration", "validation", "test")}
    )
    comparisons = {}
    calibrated = {}
    for name, candidate in candidates.items():
        candidate.fit(matrix["train"], train["label"])
        sigmoid = LogisticRegression(random_state=SEED).fit(
            margins(candidate, matrix["calibration"]), calibration["label"]
        )
        calibrated[name] = sigmoid
        probabilities = sigmoid.predict_proba(margins(candidate, matrix["validation"]))[:, 1]
        threshold = max(
            np.arange(0.10, 0.91, 0.05),
            key=lambda t: (
                f1_score(validation["label"], probabilities >= t, zero_division=0),
                -abs(t - 0.5),
            ),
        )
        comparisons[name] = {
            "threshold": round(float(threshold), 2),
            **metrics(validation["label"], probabilities, threshold),
        }
    best = max(comparisons, key=lambda name: comparisons[name]["f1"])
    # Keep linear, per-input contributions when validation F1 is within 0.03 of the nonlinear alternative.
    linear = [name for name in candidates if hasattr(candidates[name], "coef_")]
    explainable = max(linear, key=lambda name: comparisons[name]["f1"])
    chosen = explainable if comparisons[best]["f1"] - comparisons[explainable]["f1"] <= 0.03 else best
    classifier, sigmoid = candidates[chosen], calibrated[chosen]
    threshold = comparisons[chosen]["threshold"]
    probability = sigmoid.predict_proba(margins(classifier, matrix["test"]))[:, 1]
    observed, forecast = calibration_curve(test["label"], probability, n_bins=8, strategy="quantile")
    report = {
        "scanner": kind,
        "dataset": REFERENCES[kind],
        "positive_label": TARGETS[kind],
        "algorithm": chosen,
        "threshold": threshold,
        "seed": SEED,
        "trained_at": datetime.now(UTC).isoformat(),
        "versions": {
            "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "features": "word and bigram TF-IDF" if kind != "url" else "offline hostname lexical features",
        "split": {
            key: {
                "rows": len(value),
                "groups": value["group"].nunique(),
                "positives": int(value["label"].sum()),
            }
            for key, value in splits.items()
        },
        "eda": eda,
        "validation_comparison": comparisons,
        "test": metrics(test["label"], probability, threshold),
        "calibration_curve": {"predicted": forecast.tolist(), "observed": observed.tolist()},
        "risk_band_positive_rates": band_rates(test["label"].to_numpy(), probability),
    }
    output.mkdir(parents=True, exist_ok=True)
    evaluation.mkdir(parents=True, exist_ok=True)
    temporary = output / f".{kind}.joblib"
    joblib.dump(
        {"transformer": transformer, "classifier": classifier, "calibrator": sigmoid},
        temporary,
        compress=3,
    )
    checksum = sha256(temporary)
    report["checksum"] = checksum
    report["version"] = checksum[:16]
    report["file"] = f"{kind}-{checksum[:16]}.joblib"
    temporary.replace(output / report["file"])
    serialized = json.dumps(report, indent=2) + "\n"
    manifest_tmp = output / f".{kind}.json"
    manifest_tmp.write_text(serialized)
    manifest_tmp.replace(output / f"{kind}.json")
    (evaluation / f"{kind}.json").write_text(serialized)
    return report


def band_rates(labels, probabilities):
    values = [0, 0.30, 0.60, 0.80, 1.01]
    result = []
    for lower, upper in zip(values, values[1:]):
        mask = (probabilities >= lower) & (probabilities < upper)
        result.append(
            {
                "lower": lower,
                "upper": min(upper, 1),
                "rows": int(mask.sum()),
                "positive_rate": float(labels[mask].mean()) if mask.any() else None,
            }
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sms", type=Path, default=ROOT / "datasets/sms.zip")
    parser.add_argument("--urls", type=Path, default=ROOT / "datasets/urls.zip")
    parser.add_argument("--emails", type=Path, help="Optional locally downloaded phishing email CSV")
    parser.add_argument("--jobs", type=Path, help="Optional locally authorized EMSCAD CSV")
    parser.add_argument("--only", choices=REFERENCES, help="Train only the named scanner")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--evaluation", type=Path, default=ROOT / "evaluation")
    parser.add_argument("--url-limit", type=int, default=45000)
    args = parser.parse_args()
    sources = {"message": args.sms, "url": args.urls}
    if args.emails:
        sources["email"] = args.emails
    if args.jobs:
        sources["job"] = args.jobs
    if args.only:
        if args.only not in sources:
            parser.error(f"--{args.only}s is required for {args.only} training.")
        sources = {args.only: sources[args.only]}
    for kind, path in sources.items():
        if not path.is_file():
            parser.error(f"Missing {path}. See DATASETS.md.")
        frame, eda = read_dataset(kind, path, args.url_limit)
        report = fit_model(kind, frame, eda, args.output, args.evaluation)
        print(f"{kind}: {report['algorithm']}, held-out F1={report['test']['f1']:.3f}", flush=True)


if __name__ == "__main__":
    main()
