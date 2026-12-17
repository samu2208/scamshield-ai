"""Exercise MySQL persistence using unique synthetic accounts and remove them afterwards."""

from uuid import uuid4

from app import create_app
from app.blueprints.auth import create_user
from app.extensions import db
from app.models import Scan, User

PASSWORD = "Synthetic smoke account only"


def main():
    app = create_app()
    assert app.config["SQLALCHEMY_DATABASE_URI"].startswith("mysql+"), "This smoke test requires MySQL."
    suffix = uuid4().hex[:10]
    email = f"smoke_{suffix}@example.org"
    reviewer_email = f"review_{suffix}@example.org"
    client = app.test_client()
    admin = app.test_client()

    def csrf(browser):
        return browser.get("/api/v1/session").json["data"]["csrf_token"]

    def form(browser, path, **data):
        return browser.post(path, data={**data, "csrf_token": csrf(browser)})

    def submit(path, **data):
        return client.post(path, json=data, headers={"X-CSRFToken": csrf(client)})

    try:
        with app.app_context():
            create_user("review_" + suffix, reviewer_email, PASSWORD, "admin")
            db.session.commit()
            print("MySQL server:", db.session.execute(db.text("select version()")).scalar_one())
        assert (
            form(
                client, "/register", username="smoke_" + suffix, email=email, password=PASSWORD
            ).status_code
            == 302
        )
        assert form(client, "/login", email=email, password=PASSWORD).headers["Location"] == "/dashboard"
        scan = submit("/api/v1/scans/message", text="Meet me in the library tomorrow.", save=True)
        assert scan.status_code == 201 and scan.json["data"]["model_version"]
        scan_id = scan.json["data"]["id"]
        assert client.get("/api/v1/dashboard").json["data"]["total"] == 1
        assert client.get(f"/history/{scan_id}/pdf").data.startswith(b"%PDF")
        assert form(admin, "/login", email=reviewer_email, password=PASSWORD).status_code == 302
        assert admin.get(f"/history/{scan_id}").status_code == 404
        report = submit(
            "/api/v1/reports",
            category="UPI fraud",
            description="Synthetic test report",
            consent=True,
            region="Gujarat",
            loss="135.50",
        )
        assert report.status_code == 201
        report_id = report.json["data"]["id"]
        assert form(admin, f"/admin/reports/{report_id}", decision="approved").status_code == 303
        assert admin.get("/admin/").status_code == 200
        assert (
            form(
                client, "/profile", action="delete", current_password=PASSWORD, confirm="DELETE"
            ).status_code
            == 302
        )
        with app.app_context():
            assert db.session.get(Scan, scan_id) is None
        print(
            "MySQL workflow passed: registration, login, inference, saved history, PDF, moderation, ownership and deletion."
        )
    finally:
        with app.app_context():
            db.session.execute(db.delete(User).where(User.email.in_([email, reviewer_email])))
            db.session.commit()


if __name__ == "__main__":
    main()
