from functools import wraps

from flask import Blueprint, g, jsonify, request
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy.exc import IntegrityError

from ..extensions import db, limiter
from ..services.community import submit_feedback, submit_report
from ..services.inference import SCANNERS, analyse
from ..services.records import dashboard_data, owned_scan, scan_query, scan_summary, store_scan
from .admin import db_alive
from .scanner import registry

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def response(data=None, status=200, error=None):
    return jsonify(success=error is None, data=data, error=error, request_id=g.request_id), status


def private(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return response(status=401, error="Sign in to access this resource.")
        return view(*args, **kwargs)

    return wrapped


def payload():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ValueError("Send a JSON object with Content-Type application/json.")
    return value


@bp.get("/health")
def health():
    ready = db_alive()
    return response(
        {"database": "ok" if ready else "unavailable"},
        status=200 if ready else 503,
        error=None if ready else "Service unavailable",
    )


@bp.get("/session")
def session_details():
    return response({"csrf_token": generate_csrf(), "authenticated": current_user.is_authenticated})


@bp.post("/scans/<kind>")
@limiter.limit("20 per minute")
def predict(kind):
    if kind not in SCANNERS:
        return response(status=404, error="Scanner not found.")
    try:
        data = payload()
        if data.get("save") is True and not current_user.is_authenticated:
            return response(status=401, error="Sign in to save scans.")
        result, manifest = analyse(kind, data, registry())
    except ValueError as error:
        return response(status=400, error=str(error))
    if data.get("save") is True:
        return response(scan_summary(store_scan(current_user.id, result, manifest), details=True), 201)
    return response(result)


@bp.get("/scans")
@private
def list_scans():
    try:
        query = scan_query(current_user.id, request.args)
    except ValueError as error:
        return response(status=400, error=str(error))
    scans = db.paginate(
        query,
        per_page=min(50, max(1, request.args.get("per_page", 15, type=int))),
        max_per_page=50,
        error_out=False,
    )
    return response(
        {
            "items": [scan_summary(scan) for scan in scans.items],
            "page": scans.page,
            "pages": scans.pages,
            "total": scans.total,
            "per_page": scans.per_page,
        }
    )


@bp.route("/scans/<scan_id>", methods=["GET", "DELETE"])
@private
def scan_details(scan_id):
    scan = owned_scan(current_user.id, scan_id)
    if request.method == "DELETE":
        db.session.delete(scan)
        db.session.commit()
        return response({"deleted": True})
    return response(scan_summary(scan, details=True))


@bp.get("/dashboard")
@private
def dashboard():
    return response(dashboard_data(current_user.id))


@bp.post("/reports")
@private
@limiter.limit("5 per minute")
def reports():
    try:
        report = submit_report(current_user.id, payload())
    except ValueError as error:
        return response(status=400, error=str(error))
    return response({"id": report.id, "status": report.moderation_status}, 201)


@bp.post("/feedback")
@private
@limiter.limit("10 per minute")
def feedback():
    try:
        item = submit_feedback(current_user.id, payload())
    except ValueError as error:
        return response(status=400, error=str(error))
    except IntegrityError:
        db.session.rollback()
        return response(status=409, error="A concurrent update occurred. Please retry.")
    return response({"id": item.id, "status": item.review_status}, 201)


@bp.get("/models")
def models():
    entries = registry().versions()
    public = (
        "scanner",
        "version",
        "algorithm",
        "dataset",
        "trained_at",
        "positive_label",
        "threshold",
        "test",
    )
    return response([{key: model[key] for key in public} for model in entries])
