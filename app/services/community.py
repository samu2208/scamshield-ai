from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import abort

from ..extensions import db
from ..models import Feedback, ScamReport
from .privacy import sanitize
from .records import IST, owned_scan
from .rules import CATEGORIES

REPORT_CATEGORIES = (*CATEGORIES, "Other suspicious message")
REGIONS = (
    "Andaman and Nicobar Islands",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Lakshadweep",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)
FEEDBACK_TYPES = ("correct", "incorrect", "false positive", "false negative")


def field(payload, name, limit):
    text = payload.get(name, "")
    if not isinstance(text, str) or len(text) > limit:
        raise ValueError(
            f"{name.replace('_', ' ').capitalize()} must be text within {limit} characters."
        )
    return text.strip()


def submit_report(owner, payload):
    category = field(payload, "category", 64)
    description = field(payload, "description", 2000)
    region = field(payload, "region", 64)
    sender = field(payload, "sender", 255)
    incident = field(payload, "incident_date", 10)
    amount = field(payload, "loss", 16)
    if category not in REPORT_CATEGORIES or len(description) < 12:
        raise ValueError("Choose a category and describe the incident in at least 12 characters.")
    if payload.get("consent") is not True:
        raise ValueError("Confirm consent for anonymized publication.")
    if region and region not in REGIONS:
        raise ValueError("Choose an Indian state or union territory from the list.")
    try:
        incident_date = date.fromisoformat(incident) if incident else None
        loss = Decimal(amount) if amount else None
        if loss is not None and (
            not loss.is_finite()
            or not 0 <= loss <= Decimal("9999999999.99")
            or loss.as_tuple().exponent < -2
        ):
            raise ValueError
        if incident_date and incident_date > datetime.now(IST).date():
            raise ValueError
    except (ValueError, InvalidOperation):
        raise ValueError(
            "Enter a valid past date and a nonnegative INR amount with up to two decimals."
        ) from None
    report = ScamReport(
        user_id=owner,
        scam_category=category,
        redacted_description=sanitize(description),
        redacted_sender=sanitize(sender) if sender else None,
        reported_loss_inr=loss,
        incident_date=incident_date,
        region=region or None,
        consent_given=True,
    )
    db.session.add(report)
    db.session.commit()
    return report


def submit_feedback(owner, payload):
    scan_id = field(payload, "scan_id", 32)
    kind = field(payload, "feedback_type", 20)
    comments = field(payload, "comments", 1000)
    if kind not in FEEDBACK_TYPES:
        raise ValueError("Choose a supported feedback type.")
    owned_scan(owner, scan_id)
    feedback = db.session.scalar(db.select(Feedback).filter_by(scan_id=scan_id, user_id=owner))
    if not feedback:
        feedback = Feedback(scan_id=scan_id, user_id=owner)
        db.session.add(feedback)
    feedback.feedback_type = kind
    feedback.redacted_comments = sanitize(comments)
    feedback.review_status = "pending"
    db.session.commit()
    return feedback


def moderate(report_id, decision, reviewer):
    from ..models import utcnow

    if decision not in {"approved", "rejected"}:
        abort(400)
    report = db.session.scalar(db.select(ScamReport).where(ScamReport.id == report_id).with_for_update())
    if report is None:
        abort(404)
    report.moderation_status = decision
    report.reviewed_at = utcnow()
    report.reviewed_by = reviewer
    return report
