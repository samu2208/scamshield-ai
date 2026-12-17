from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db, limiter
from ..models import AwarenessArticle, ScamReport
from ..services.community import REGIONS, REPORT_CATEGORIES, submit_feedback, submit_report
from ..services.inference import SCANNERS

bp = Blueprint("main", __name__)
RESOURCES = (
    (
        "Financial cyber fraud",
        "Contact your bank or payment provider promptly. In India, call 1930 and file a report "
        "through the National Cyber Crime Reporting Portal. Keep the transaction reference and relevant messages.",
        "https://mrm-ncrp.mha.gov.in/restoration/",
    ),
    (
        "UPI and OTP",
        "Keep your PIN and OTP private. Check incoming funds in your own payment app. A PIN prompt "
        "can authorize money leaving your account.",
        "https://www.npci.org.in/fraud-awareness",
    ),
    (
        "Recruitment",
        "Confirm the role on the employer’s careers page. Verify the recruiter before sharing identity "
        "documents or responding to a fee request.",
        "https://ndrf.mha.gov.in/en/cyberawareness/cyber-awreness.html",
    ),
    (
        "Phishing",
        "Use an official app or an address you already know. Check the full sender address and verify unexpected "
        "requests through a known contact.",
        "https://ndrf.mha.gov.in/en/cyberawareness/cyber-awreness.html",
    ),
    (
        "Online shopping",
        "Check the merchant’s reputation, refund policy and official contact details. Review the payee "
        "and amount before approval.",
        "https://www.npci.org.in/fraud-awareness",
    ),
    (
        "Investment offers",
        "Treat guaranteed returns and time pressure as warning signs. Check who is making the offer "
        "before sending money or documents.",
        "https://www.npci.org.in/fraud-awareness",
    ),
    (
        "Parcels and service alerts",
        "Check a tracking number or bill in the official app. Verify unexpected redelivery "
        "charges or disconnection threats independently.",
        "https://ndrf.mha.gov.in/en/cyberawareness/cyber-awreness.html",
    ),
)


@bp.get("/")
def home():
    return render_template("home.html", scanners=SCANNERS)


@bp.get("/about")
@bp.get("/privacy")
@bp.get("/terms")
def info():
    return render_template("info.html", page=request.path.strip("/"))


@bp.get("/awareness")
def awareness():
    articles = db.session.scalars(
        db.select(AwarenessArticle)
        .filter_by(is_published=True)
        .order_by(AwarenessArticle.published_at.desc())
    ).all()
    return render_template("awareness.html", resources=RESOURCES, articles=articles)


@bp.get("/community")
def community():
    # Only structured, reviewed category totals reach the public page.
    aggregates = db.session.execute(
        db.select(ScamReport.scam_category, func.count())
        .where(ScamReport.moderation_status == "approved")
        .group_by(ScamReport.scam_category)
        .order_by(ScamReport.scam_category)
    ).all()
    return render_template(
        "community.html", categories=REPORT_CATEGORIES, regions=REGIONS, totals=aggregates
    )


@bp.post("/community")
@login_required
@limiter.limit("5 per minute")
def community_submit():
    payload = request.form.to_dict()
    payload["consent"] = payload.get("consent") == "yes"
    try:
        submit_report(current_user.id, payload)
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("Report submitted for moderation.", "success")
    return redirect(url_for("main.community"), 303)


@bp.post("/history/<scan_id>/feedback")
@login_required
@limiter.limit("10 per minute")
def feedback(scan_id):
    try:
        submit_feedback(current_user.id, {**request.form.to_dict(), "scan_id": scan_id})
    except ValueError as error:
        flash(str(error), "error")
    else:
        flash("Feedback saved.", "success")
    return redirect(url_for("scanner.details", scan_id=scan_id), 303)
