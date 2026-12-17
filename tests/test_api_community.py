import pytest
from conftest import api, form

from app.extensions import db
from app.models import ScamReport


@pytest.mark.parametrize(
    "payload",
    [{}, {"text": ""}, {"text": " "}, {"text": 5}, {"text": "x" * 6001}, {"text": "OK", "save": "true"}],
)
def test_input_validation(client, payload):
    response = api(client, "POST", "/scans/message", payload)
    assert response.status_code == 400
    assert set(response.json) == {"success", "data", "error", "request_id"}


def test_api_status_csrf_and_rate_limiting(client):
    assert client.get("/api/v1/health").json["data"]["database"] == "ok"
    assert client.get("/api/v1/scans").status_code == 401
    assert client.post("/api/v1/scans/url", json={"url": "example.org"}).status_code == 400
    assert api(client, "POST", "/scans/message", {"text": "Hello", "save": True}).status_code == 401
    assert client.post("/community").status_code == 400
    for _ in range(19):
        response = api(client, "POST", "/scans/upi", {"text": "Hello"})
        assert response.status_code == 200
    assert api(client, "POST", "/scans/upi", {"text": "Hello"}).status_code == 429


def test_community_moderation_exposes_only_aggregates(app, account, admin):
    data = {
        "category": "UPI fraud",
        "description": "Parcel contact private@upi PIN: 8391.",
        "sender": "+91 98765 43210",
        "loss": "112.50",
        "region": "Gujarat",
        "consent": True,
    }
    assert api(account, "POST", "/reports", {**data, "consent": False}).status_code == 400
    assert api(account, "POST", "/reports", {**data, "loss": "NaN"}).status_code == 400
    result = api(account, "POST", "/reports", data)
    assert result.status_code == 201
    assert result.json["data"]["status"] == "pending"
    report_id = result.json["data"]["id"]
    assert b"No approved community reports yet." in account.get("/community").data
    assert form(admin, f"/admin/reports/{report_id}", decision="approved").status_code == 303
    public = app.test_client().get("/community")
    assert b"UPI fraud" in public.data
    for private in (b"Parcel contact", b"private@upi", b"8391", b"98765", b"112.50"):
        assert private not in public.data
    with app.app_context():
        report = db.session.get(ScamReport, report_id)
        assert report.moderation_status == "approved"
        assert report.reviewed_by is not None
        assert "private@upi" not in report.redacted_description
    assert form(admin, f"/admin/reports/{report_id}", decision="rejected").status_code == 303
    assert b"No approved community reports yet." in account.get("/community").data


def test_admin_manage_articles_and_feedback(account, admin):
    article_data = {
        "title": "Check the recipient",
        "slug": "check-recipient",
        "category": "payments",
        "content": "Check the amount inside your payment app.",
        "source_url": "https://www.npci.org.in/fraud-awareness",
        "published": "yes",
    }
    assert form(admin, "/admin/articles", **article_data).status_code == 303
    assert b"Check the recipient" in account.get("/awareness").data
    assert form(admin, "/admin/articles/1", action="delete").status_code == 303
    assert b"Check the recipient" not in account.get("/awareness").data
    scan = api(account, "POST", "/scans/upi", {"text": "collect request", "save": True}).json["data"]
    feedback = api(
        account, "POST", "/feedback", {"scan_id": scan["id"], "feedback_type": "false positive"}
    )
    assert form(admin, f"/admin/feedback/{feedback.json['data']['id']}").status_code == 303


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/about",
        "/privacy",
        "/terms",
        "/awareness",
        "/community",
        "/scan",
        "/scan/auto",
        "/scan/message",
        "/scan/job",
        "/scan/email",
        "/scan/upi",
        "/scan/url",
        "/login",
        "/register",
    ],
)
def test_public_page_loads(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b"<main" in response.data
