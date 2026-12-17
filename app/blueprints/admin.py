import re
from urllib.parse import urlsplit

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from ..extensions import db, limiter
from ..models import AuditLog, AwarenessArticle, Feedback, ModelVersion, ScamReport, User, utcnow
from ..services.community import field, moderate
from ..services.records import aggregate_categories
from .auth import admin_required, audit
from .scanner import registry

bp = Blueprint("admin", __name__, url_prefix="/admin")


def db_alive():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db.session.rollback()
        return False
    return True


@bp.get("/")
@admin_required
def index():
    reports = db.paginate(
        db.select(ScamReport).order_by(ScamReport.created_at.desc()),
        per_page=15,
        max_per_page=15,
        error_out=False,
    )
    return render_template(
        "admin.html",
        users=db.session.scalar(db.select(func.count(User.id))),
        categories=aggregate_categories(),
        reports=reports,
        feedback_rows=db.session.scalars(
            db.select(Feedback).order_by(Feedback.created_at.desc()).limit(25)
        ).all(),
        events=db.session.scalars(
            db.select(AuditLog).order_by(AuditLog.created_at.desc()).limit(30)
        ).all(),
        articles=db.session.scalars(db.select(AwarenessArticle).order_by(AwarenessArticle.title)).all(),
        models=registry().versions(),
        tracked_models=db.session.scalars(
            db.select(ModelVersion).order_by(ModelVersion.created_at.desc()).limit(20)
        ).all(),
        healthy=db_alive(),
    )


@bp.post("/reports/<int:report_id>")
@admin_required
@limiter.limit("30 per minute")
def review_report(report_id):
    moderate(report_id, request.form.get("decision"), current_user.id)
    audit("community_report_reviewed", current_user.id)
    db.session.commit()
    flash("Moderation decision saved.", "success")
    return redirect(url_for("admin.index"), 303)


@bp.post("/feedback/<int:feedback_id>")
@admin_required
def review_feedback(feedback_id):
    feedback = db.get_or_404(Feedback, feedback_id)
    feedback.review_status = "reviewed"
    audit("feedback_reviewed", current_user.id)
    db.session.commit()
    return redirect(url_for("admin.index"), 303)


@bp.post("/articles")
@bp.post("/articles/<int:article_id>")
@admin_required
@limiter.limit("15 per minute")
def article(article_id=None):
    item = db.get_or_404(AwarenessArticle, article_id) if article_id else AwarenessArticle()
    if request.form.get("action") == "delete":
        if not article_id:
            abort(400)
        db.session.delete(item)
        audit("article_deleted", current_user.id)
        db.session.commit()
        return redirect(url_for("admin.index"), 303)
    try:
        fields = {"title": 120, "slug": 100, "category": 64, "content": 3500, "source_url": 500}
        values = {key: field(request.form, key, size) for key, size in fields.items()}
        if not all(values[key] for key in ("title", "category", "content")) or not re.fullmatch(
            r"[a-z0-9]+(?:-[a-z0-9]+)*", values["slug"]
        ):
            raise ValueError("Provide a title, lowercase slug, category and article text.")
        if values["source_url"]:
            source = urlsplit(values["source_url"])
            if source.scheme != "https" or not source.hostname or source.username is not None:
                raise ValueError("Use a valid HTTPS source URL.")
        for key, value in values.items():
            setattr(item, key, value)
        item.is_published = request.form.get("published") == "yes"
        item.published_at = (item.published_at or utcnow()) if item.is_published else None
        db.session.add(item)
        audit("article_saved", current_user.id)
        db.session.commit()
    except (ValueError, IntegrityError) as error:
        db.session.rollback()
        flash(str(error) if isinstance(error, ValueError) else "Choose a unique article slug.", "error")
    else:
        flash("Article saved.", "success")
    return redirect(url_for("admin.index"), 303)
