from datetime import UTC, datetime

import sqlalchemy as sa
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow():
    return datetime.now(UTC).replace(tzinfo=None)


class Timestamp:
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class User(Timestamp, UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32), nullable=False, unique=True)
    email = db.Column(db.String(254), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default="user")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    session_epoch = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    last_login_at = db.Column(db.DateTime)

    def get_id(self):
        return f"{self.id}:{self.session_epoch}"

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class ModelVersion(Timestamp, db.Model):
    __tablename__ = "model_versions"
    id = db.Column(db.Integer, primary_key=True)
    scanner_type = db.Column(db.String(16), nullable=False)
    version = db.Column(db.String(64), nullable=False)
    artifact_checksum = db.Column(db.String(64), nullable=False)
    metadata_json = db.Column(db.JSON, nullable=False)
    __table_args__ = (db.UniqueConstraint("scanner_type", "version", name="uq_model_version"),)


class Scan(Timestamp, db.Model):
    __tablename__ = "scans"
    id = db.Column(db.String(32), primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scanner_type = db.Column(db.String(16), nullable=False)
    redacted_input = db.Column(db.Text, nullable=False)
    predicted_category = db.Column(db.String(64), nullable=False)
    risk_score = db.Column(db.SmallInteger, nullable=False)
    risk_level = db.Column(db.String(16), nullable=False)
    model_confidence = db.Column(db.Float)
    model_version_id = db.Column(db.ForeignKey("model_versions.id", ondelete="RESTRICT"))
    result = db.Column(db.JSON, nullable=False)
    indicators = db.relationship("ScanIndicator", cascade="all, delete-orphan", passive_deletes=True)
    __table_args__ = (
        db.Index("ix_scans_owner_date", "user_id", "created_at"),
        db.Index("ix_scans_owner_category_risk", "user_id", "predicted_category", "risk_level"),
        sa.CheckConstraint("risk_score BETWEEN 0 AND 100", name="ck_scans_score"),
    )


class ScanIndicator(Timestamp, db.Model):
    __tablename__ = "scan_indicators"
    id = db.Column(db.Integer, primary_key=True)
    scan_id = db.Column(db.ForeignKey("scans.id", ondelete="CASCADE"), index=True, nullable=False)
    indicator_type = db.Column(db.String(64), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    severity = db.Column(db.SmallInteger, nullable=False)
    source_type = db.Column(db.String(16), nullable=False, default="rule")


class ScamReport(Timestamp, db.Model):
    __tablename__ = "scam_reports"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scam_category = db.Column(db.String(64), nullable=False)
    redacted_description = db.Column(db.Text, nullable=False)
    redacted_sender = db.Column(db.String(255))
    reported_loss_inr = db.Column(db.Numeric(12, 2))
    incident_date = db.Column(db.Date)
    region = db.Column(db.String(64))
    moderation_status = db.Column(db.String(16), nullable=False, default="pending", index=True)
    consent_given = db.Column(db.Boolean, nullable=False)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.ForeignKey("users.id", ondelete="SET NULL"))


class Feedback(Timestamp, db.Model):
    __tablename__ = "feedback"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scan_id = db.Column(db.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False)
    feedback_type = db.Column(db.String(20), nullable=False)
    redacted_comments = db.Column(db.Text, nullable=False)
    review_status = db.Column(db.String(16), nullable=False, default="pending")
    __table_args__ = (db.UniqueConstraint("scan_id", "user_id", name="uq_feedback_owner_scan"),)


class AwarenessArticle(Timestamp, db.Model):
    __tablename__ = "awareness_articles"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(100), nullable=False, unique=True)
    category = db.Column(db.String(64), nullable=False)
    content = db.Column(db.Text, nullable=False)
    source_url = db.Column(db.String(500))
    is_published = db.Column(db.Boolean, nullable=False, default=False)
    published_at = db.Column(db.DateTime)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AuditLog(Timestamp, db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id", ondelete="SET NULL"))
    action = db.Column(db.String(64), nullable=False, index=True)
    event_type = db.Column(db.String(24), nullable=False)
