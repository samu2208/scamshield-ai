from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    stream_with_context,
    url_for,
)
from flask_login import current_user, login_required

from ..extensions import db, limiter
from ..models import Scan
from ..services.records import RISK_LEVELS, csv_rows, dashboard_data, owned_scan, scan_query

bp = Blueprint("dashboard", __name__)


@bp.get("/dashboard")
@login_required
def index():
    return render_template("dashboard.html", data=dashboard_data(current_user.id))


@bp.get("/history")
@login_required
def history():
    try:
        query = scan_query(current_user.id, request.args)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("dashboard.history"))
    scans = db.paginate(query, per_page=15, max_per_page=15, error_out=False)
    filters = request.args.to_dict()
    filters.pop("page", None)
    return render_template("history.html", scans=scans, filters=filters, risk_levels=RISK_LEVELS)


@bp.get("/history/export.csv")
@login_required
@limiter.limit("6 per minute")
def export_csv():
    try:
        query = scan_query(current_user.id, request.args)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("dashboard.history"))

    @stream_with_context
    def generate():
        yield from csv_rows(db.session.scalars(query).yield_per(500))

    return Response(
        generate(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=scamshield-history.csv"},
    )


@bp.post("/history/<scan_id>/delete")
@login_required
def delete(scan_id):
    db.session.delete(owned_scan(current_user.id, scan_id))
    db.session.commit()
    flash("Scan deleted.", "success")
    return redirect(url_for("dashboard.history"))


@bp.post("/history/clear")
@login_required
def clear():
    if request.form.get("confirm") == "DELETE":
        db.session.execute(db.delete(Scan).where(Scan.user_id == current_user.id))
        db.session.commit()
        flash("Scan history deleted.", "success")
    else:
        flash("Type DELETE to confirm clearing your history.", "error")
    return redirect(url_for("dashboard.history"))
