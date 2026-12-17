import hashlib
import json
import logging
from pathlib import Path
from threading import RLock

import joblib
import numpy as np
import sklearn

from .privacy import model_text, normalized, sanitize
from .rules import ADVICE, category, text_indicators, url_indicators
from .url_features import model_url_features, parse_url

SCANNERS = {
    "auto": ("Quick scan", "Find warning signs and a likely category in a pasted message."),
    "job": ("Job offer", "Check recruitment fees, hiring promises and recruiter details."),
    "message": ("SMS & WhatsApp", "Analyse English messages for spam patterns and scam indicators."),
    "email": ("Email phishing", "Check the message, sender, reply address and pasted headers."),
    "upi": ("UPI & payments", "Review a collect request, cashback offer or refund message."),
    "url": ("Suspicious URL", "Inspect the text of a link without opening it."),
}
FIELDS = {
    "auto": (("text", "Message", 6000, True),),
    "message": (("text", "Message", 6000, True),),
    "job": (
        ("title", "Job title", 160, False),
        ("company", "Company name", 160, False),
        ("description", "Job description", 5000, True),
        ("salary", "Offered salary", 120, False),
        ("location", "Location", 160, False),
        ("recruitment_email", "Recruiter email", 254, False),
        ("website", "Website URL", 2048, False),
        ("fee", "Fee information", 500, False),
        ("interview", "Interview details", 700, False),
        ("requirements", "Additional requirements", 1000, False),
    ),
    "email": (
        ("sender", "Sender email or display name and address", 350, False),
        ("subject", "Subject", 300, False),
        ("body", "Email body", 6000, True),
        ("reply_to", "Reply-to address", 350, False),
        ("headers", "Optional raw headers", 2500, False),
        ("links", "Embedded links", 1800, False),
    ),
    "upi": (("text", "Payment request or message", 6000, True),),
    "url": (("url", "Website URL", 2048, True),),
}
TRAINABLE = ("message", "url", "job", "email")
ADVISORY = "This advisory estimate cannot establish whether a communication, website or payment request is legitimate."


def calibrated_score(bundle, matrix):
    classifier = bundle["classifier"]
    if hasattr(classifier, "decision_function"):
        margin = np.asarray(classifier.decision_function(matrix)).reshape(-1, 1)
    else:
        raw = classifier.predict_proba(matrix)[:, 1].clip(1e-6, 1 - 1e-6)
        margin = np.log(raw / (1 - raw)).reshape(-1, 1)
    return bundle["calibrator"].predict_proba(margin)[:, 1]


def contributions(bundle, matrix, probability):
    transformer = bundle["transformer"]
    names = (
        transformer.named_steps["dictionary"].get_feature_names_out()
        if hasattr(transformer, "named_steps")
        else transformer.get_feature_names_out()
    )
    classifier = bundle["classifier"]
    row = matrix.tocsr()
    if hasattr(classifier, "coef_"):
        slope = bundle["calibrator"].coef_[0, 0]
        effects = [
            (names[i], float(value * classifier.coef_[0, i] * slope))
            for i, value in zip(row.indices, row.data)
        ]
        unit = "calibrated log-odds contribution"
    else:
        # Tree model: zero each active feature and measure the local probability difference.
        dense = row.toarray()
        without = np.repeat(dense, len(row.indices), axis=0)
        without[np.arange(len(row.indices)), row.indices] = 0
        differences = probability - calibrated_score(bundle, without) if len(without) else []
        effects = list(zip(names[row.indices], differences))
        unit = "score change with feature set to zero"
    effects.sort(key=lambda entry: abs(entry[1]), reverse=True)
    return [
        {
            "feature": sanitize(name),
            "effect": round(float(weight), 4),
            "direction": "raises signal" if weight > 0 else "lowers signal",
        }
        for name, weight in effects[:6]
        if abs(weight) > 0.00005
    ], unit


class ModelRegistry:
    def __init__(self, directory):
        self.directory = Path(directory)
        self._lock = RLock()
        self._loaded = {}

    def get(self, kind):
        with self._lock:
            if kind in self._loaded:
                return self._loaded[kind]
            try:
                manifest = json.loads((self.directory / f"{kind}.json").read_text())
                checksum = manifest["checksum"]
                expected = f"{kind}-{checksum[:16]}.joblib"
                if manifest["file"] != expected or manifest["scanner"] != kind:
                    raise ValueError("Unexpected model manifest")
                if manifest["versions"]["sklearn"] != sklearn.__version__:
                    raise ValueError("Artifact and scikit-learn versions differ")
                path = self.directory / expected
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                        raise ValueError("Artifact checksum mismatch")
                    stream.seek(0)
                    bundle = joblib.load(stream)
            except FileNotFoundError:
                return None
            except (ValueError, OSError, EOFError, KeyError, TypeError, ImportError):
                logging.getLogger(__name__).warning("Model unavailable for scanner %s", kind)
                return None
            self._loaded[kind] = manifest, bundle
            return self._loaded[kind]

    def versions(self):
        return [entry[0] for kind in TRAINABLE if (entry := self.get(kind))]


def validate(kind, payload):
    if not isinstance(payload, dict):
        raise ValueError("Submit a JSON object or scanner form.")
    fields = {}
    for name, label, limit, required in FIELDS[kind]:
        value = payload.get(name, "")
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"{label} must be text with at most {limit} characters.")
        value = value.strip() if kind == "url" else normalized(value).strip()
        if len(value) > limit or (required and not value):
            raise ValueError(f"Enter {label.lower()} within the {limit}-character limit.")
        fields[name] = value
    if "save" in payload and not isinstance(payload["save"], bool):
        raise ValueError("The save option must be true or false.")
    return fields


def url_candidate(value):
    candidate = value.strip()
    if " " not in candidate and ("." in candidate or "://" in candidate):
        try:
            parse_url(candidate)
        except ValueError:
            return False
        return True
    return False


def score_band(points):
    return (
        "very high"
        if points >= 80
        else "high"
        if points >= 60
        else "moderate"
        if points >= 30
        else "low"
    )


def model_risk(kind, probability, threshold):
    if kind == "message":
        return round(probability * 65)
    if probability < threshold:
        return min(59, round(60 * probability / threshold))
    return round(60 + 40 * (probability - threshold) / (1 - threshold))


def analyse(kind, payload, registry):
    fields = validate(kind, payload)
    text = " ".join(filter(None, fields.values()))
    routed = kind
    if kind == "auto":
        if url_candidate(text):
            routed = "url"
        else:
            hits = {
                name
                for name in ("job", "upi", "email")
                if any(
                    hit["name"]
                    in {
                        "Recruitment fee",
                        "Unusual hiring process",
                        "Payment to receive money",
                        "Collect request",
                        "Login instruction",
                        "Requested payment",
                    }
                    for hit in text_indicators(name, text, {"company": "unspecified"})
                )
            }
            routed = hits.pop() if len(hits) == 1 else "auto"
    if routed == "url":
        parse_url(text)
        rules = url_indicators(text)
        preview = "[URL withheld] · " + str(len(text)) + " characters"
        model_input = model_url_features(text)
    else:
        rules = text_indicators(routed, text, fields)
        preview = sanitize(text)[:1500]
        model_input = model_text(text)
    model_kind = "message" if routed == "auto" else routed
    loaded = registry.get(model_kind) if model_kind in TRAINABLE else None
    probability, explanation, positive, manifest, unit = None, [], False, None, None
    model_status = (
        "experimental rules · model unavailable" if model_kind in TRAINABLE else "experimental rules"
    )
    if loaded:
        manifest, bundle = loaded
        if model_kind == "job":
            model_input = (
                model_text(
                    " ".join(fields.get(key, "") for key in ("title", "description", "requirements"))
                )
                if kind == "job"
                else model_input
            )
        matrix = bundle["transformer"].transform([model_input])
        if matrix.nnz:
            probability = float(calibrated_score(bundle, matrix)[0])
            positive = probability >= manifest["threshold"]
            explanation, unit = contributions(bundle, matrix, probability)
            model_status = "trained + rules"
        else:
            manifest = None
            model_status = "rules · model abstained (no known features)"
    rules_points = min(sum(item["points"] for item in rules), 100)
    # SMS spam probability has reduced weight because promotional spam is not equivalent to fraud.
    model_points = model_risk(model_kind, probability, manifest["threshold"]) if manifest else 0
    score = max(rules_points, model_points)
    label = category(text, routed, score, spam=positive and model_kind == "message")
    if positive and routed in {"url", "email", "job"}:
        label = "Recruitment fraud" if routed == "job" else "Phishing"
    return {
        "scanner": kind,
        "routed_scanner": routed,
        "preview": preview,
        "category": label,
        "risk_score": score,
        "risk_level": score_band(score),
        "rules_points": rules_points,
        "model_points": model_points,
        "model_version": manifest["version"] if manifest else None,
        "model_target": manifest["positive_label"] if manifest else None,
        "model_probability": round(probability, 4) if probability is not None else None,
        "model_flagged": positive if manifest else None,
        "model_status": model_status,
        "model_threshold": manifest["threshold"] if manifest else None,
        "indicators": rules,
        "contributions": explanation,
        "contribution_unit": unit,
        "recommendations": [ADVICE[routed], "Pause before sending money, credentials or documents."],
        "advisory": ADVISORY,
    }, manifest
