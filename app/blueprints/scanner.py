from datetime import UTC, datetime
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from itsdangerous import BadData, URLSafeTimedSerializer

from ..extensions import limiter
from ..services.inference import FIELDS, SCANNERS, analyse
from ..services.records import owned_scan, store_scan
from ..services.reports import make_pdf

bp = Blueprint("scanner", __name__)


def registry():
    return current_app.extensions["scamshield_models"]


@bp.get("/scan")
def hub():
    return render_template("hub.html", scanners=SCANNERS)


@bp.route("/scan/<kind>", methods=["GET", "POST"])
@limiter.limit("20 per minute", methods=["POST"])
def scan(kind):
    if kind not in SCANNERS:
        abort(404)
    values = {}
    if request.method == "POST":
        values = request.form.to_dict()
        values["save"] = values.get("save") == "yes"
        try:
            result, manifest = analyse(kind, values, registry())
        except ValueError as error:
            flash(str(error), "error")
        else:
            if current_user.is_authenticated and values["save"]:
                saved = store_scan(current_user.id, result, manifest)
                return redirect(url_for("scanner.details", scan_id=saved.id), 303)
            report_id = uuid4().hex
            token = serializer().dumps(
                {"id": report_id, "at": datetime.now(UTC).isoformat(), "result": result}
            )
            return render_template("result.html", result=result, guest_token=token, scan_id=None)
    return render_template(
        "scan.html",
        kind=kind,
        scanner=SCANNERS[kind],
        fields=FIELDS[kind],
        scanners=SCANNERS,
        values=values,
    )


def serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="ephemeral-redacted-report")


@bp.get("/history/<scan_id>")
@login_required
def details(scan_id):
    scan = owned_scan(current_user.id, scan_id)
    return render_template(
        "result.html", result=scan.result, scan_id=scan.id, guest_token=None, scanned_at=scan.created_at
    )


@bp.get("/history/<scan_id>/pdf")
@login_required
def saved_pdf(scan_id):
    scan = owned_scan(current_user.id, scan_id)
    return pdf_response(scan.result, scan.id, scan.created_at.replace(tzinfo=UTC))


@bp.post("/scan/report")
@limiter.limit("10 per minute")
def guest_pdf():
    try:
        data = serializer().loads(request.form.get("report", ""), max_age=900)
    except BadData:
        abort(400)
    return pdf_response(data["result"], data["id"], datetime.fromisoformat(data["at"]))


def pdf_response(result, report_id, timestamp):
    return send_file(
        make_pdf(result, report_id, timestamp),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"scamshield-{report_id[:12]}.pdf",
    )
