import csv
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from io import StringIO
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import abort
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import ModelVersion, Scan, ScanIndicator, utcnow

IST = ZoneInfo("Asia/Kolkata")
RISK_LEVELS = ("low", "moderate", "high", "very high")


def store_scan(owner, result, manifest):
    version = None
    if manifest:
        fields = {"scanner_type": manifest["scanner"], "version": manifest["version"]}
        version = db.session.scalar(db.select(ModelVersion).filter_by(**fields))
        if version is None:
            try:
                with db.session.begin_nested():
                    version = ModelVersion(
                        **fields, artifact_checksum=manifest["checksum"], metadata_json=manifest
                    )
                    db.session.add(version)
                    db.session.flush()
            except IntegrityError:
                version = db.session.scalar(
                    db.select(ModelVersion).filter_by(**fields).with_for_update()
                )
                if version is None:
                    raise
    scan = Scan(
        id=uuid4().hex,
        user_id=owner,
        scanner_type=result["scanner"],
        redacted_input=result["preview"],
        predicted_category=result["category"],
        risk_score=result["risk_score"],
        risk_level=result["risk_level"],
        model_confidence=result["model_probability"],
        model_version_id=version.id if version else None,
        result=result,
    )
    scan.indicators = [
        ScanIndicator(indicator_type=item["name"], description=item["detail"], severity=item["points"])
        for item in result["indicators"]
    ]
    db.session.add(scan)
    db.session.commit()
    return scan


def owned_scan(owner, scan_id):
    scan = db.session.scalar(db.select(Scan).filter_by(id=scan_id, user_id=owner))
    if not scan:
        abort(404)
    return scan


def local_midnight(day):
    return datetime.combine(day, time.min, IST).astimezone(UTC).replace(tzinfo=None)


def scan_query(owner, params):
    query = db.select(Scan).where(Scan.user_id == owner)
    search = params.get("q", "").strip()[:120]
    if search:
        query = query.where(
            Scan.redacted_input.contains(search, autoescape=True)
            | Scan.predicted_category.contains(search, autoescape=True)
        )
    category = params.get("category", "").strip()[:64]
    if category:
        query = query.where(Scan.predicted_category == category)
    risk = params.get("risk", "")
    if risk in RISK_LEVELS:
        query = query.where(Scan.risk_level == risk)
    for key, end in (("from", False), ("to", True)):
        if value := params.get(key):
            try:
                bound = local_midnight(date.fromisoformat(value) + timedelta(days=int(end)))
            except (ValueError, OverflowError):
                raise ValueError("Date filters need a valid YYYY-MM-DD date.") from None
            query = query.where(Scan.created_at < bound if end else Scan.created_at >= bound)
    return query.order_by(Scan.created_at.desc(), Scan.id.desc())


def scan_summary(scan, details=False):
    fields = {
        "id": scan.id,
        "created_at": scan.created_at.replace(tzinfo=UTC).isoformat(),
        "scanner": scan.scanner_type,
        "category": scan.predicted_category,
        "risk_score": scan.risk_score,
        "risk_level": scan.risk_level,
    }
    return {**scan.result, **fields} if details else fields


def aggregate_categories(owner=None):
    query = db.select(Scan.predicted_category, func.count()).group_by(Scan.predicted_category)
    if owner is not None:
        query = query.where(Scan.user_id == owner)
    return dict(db.session.execute(query).all())


def dashboard_data(owner):
    count_query = (
        db.select(Scan.risk_level, func.count()).where(Scan.user_id == owner).group_by(Scan.risk_level)
    )
    counts = dict(db.session.execute(count_query).all())
    recent = db.session.scalars(scan_query(owner, {}).limit(6)).all()
    indicator_query = (
        db.select(ScanIndicator.indicator_type, func.count())
        .join(Scan, Scan.id == ScanIndicator.scan_id)
        .where(Scan.user_id == owner)
        .group_by(ScanIndicator.indicator_type)
        .order_by(func.count().desc(), ScanIndicator.indicator_type)
        .limit(7)
    )
    warnings = dict(db.session.execute(indicator_query).all())
    local = utcnow().replace(tzinfo=UTC).astimezone(IST)
    month_index = local.year * 12 + local.month - 1
    months = [date(index // 12, index % 12 + 1, 1) for index in range(month_index - 5, month_index + 1)]
    dates = db.session.scalars(
        db.select(Scan.created_at).where(
            Scan.user_id == owner, Scan.created_at >= local_midnight(months[0])
        )
    ).yield_per(500)
    trend = Counter(stamp.replace(tzinfo=UTC).astimezone(IST).strftime("%Y-%m") for stamp in dates)
    return {
        "total": sum(counts.values()),
        "high": counts.get("high", 0) + counts.get("very high", 0),
        "low": counts.get("low", 0),
        "risk_counts": counts,
        "categories": aggregate_categories(owner),
        "months": {month.strftime("%Y-%m"): trend[month.strftime("%Y-%m")] for month in months},
        "warnings": warnings,
        "recent": [scan_summary(scan) for scan in recent],
        "recommendations": recent[0].result["recommendations"] if recent else [],
    }


def csv_rows(scans):
    buffer = StringIO()
    writer = csv.writer(buffer)

    def safe_cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def row(values):
        writer.writerow(map(safe_cell, values))
        content = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return content

    yield row(
        [
            "Scan ID",
            "Date/time (IST)",
            "Scanner",
            "Category",
            "Risk score",
            "Risk level",
            "Redacted input",
        ]
    )
    for scan in scans:
        yield row(
            [
                scan.id,
                scan.created_at.replace(tzinfo=UTC).astimezone(IST).isoformat(),
                scan.scanner_type,
                scan.predicted_category,
                scan.risk_score,
                scan.risk_level,
                scan.redacted_input,
            ]
        )
