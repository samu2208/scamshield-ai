from conftest import PASSWORD, form, login, register

from app.extensions import db
from app.models import AuditLog, User


def test_registration_login_logout_with_password_hash(app, client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/profile").status_code == 302
    assert register(client, "valid_user", "short").status_code == 200
    assert register(client, "valid_user").status_code == 302
    assert register(client, "valid_user").status_code == 200
    assert login(client, "valid_user", "wrong-password").status_code == 200
    assert login(client, "valid_user").headers["Location"] == "/dashboard"
    with app.app_context():
        user = db.session.scalar(db.select(User).filter_by(username="valid_user"))
        assert user.password_hash.startswith("scrypt:")
        assert PASSWORD not in user.password_hash and user.check_password(PASSWORD)
        assert user.last_login_at is not None
        assert db.session.scalar(db.select(AuditLog).filter_by(action="login_failed"))
    assert client.get("/dashboard").status_code == 200
    assert client.get("/admin/").status_code == 403
    assert form(client, "/logout").status_code == 302
    assert client.get("/dashboard").status_code == 302


def test_profile_details_password_invalidate_other_sessions(app, account):
    other = app.test_client()
    assert login(other, "scanner").status_code == 302
    assert (
        form(
            account,
            "/profile",
            action="details",
            username="updated",
            email="updated@example.org",
            current_password=PASSWORD,
        ).status_code
        == 302
    )
    assert b"updated@example.org" in account.get("/profile").data
    assert (
        form(
            account,
            "/profile",
            action="password",
            password="a-different-password-12",
            current_password=PASSWORD,
        ).status_code
        == 302
    )
    assert other.get("/dashboard").status_code == 302
    assert login(account, "updated", PASSWORD).status_code == 200
    assert login(account, "updated", "a-different-password-12").status_code == 302
    assert (
        form(
            account, "/profile", action="delete", current_password="incorrect", confirm="DELETE"
        ).status_code
        == 302
    )
    assert account.get("/profile").status_code == 200


def test_admin_access_roles_and_cli(admin, account):
    assert admin.get("/admin/").status_code == 200
    assert account.get("/admin/").status_code == 403
    assert form(account, "/admin/reports/1", decision="approved").status_code == 403
