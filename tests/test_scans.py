from datetime import UTC

import pytest
from conftest import PASSWORD, api, configured_models, form, input_value, login, register

from app.extensions import db
from app.models import Feedback, Scan, ScanIndicator
from app.services.inference import ModelRegistry, analyse, score_band
from app.services.privacy import model_text, sanitize
from app.services.records import local_midnight
from app.services.url_features import group_domain, lexical_features, model_url_features, parse_url


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "ftp://example.org",
        "https://",
        "https://a..org",
        "https://example.org:99999",
        "https://user@example.org/with space",
        "https://example.org\\path",
        "example",
        "https://example.org:0",
    ],
)
def test_invalid_url(value):
    with pytest.raises(ValueError):
        parse_url(value)


def test_url_features_are_offline_and_canonical(monkeypatch, tmp_path):
    import socket

    def blocked(*args, **kwargs):
        pytest.fail("URL scan performed network access")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    url = "https://user@a.b.login.example.co.in:444/verify/account?id=%40%41%42&next=update#test"
    result, _ = analyse("url", {"url": url}, ModelRegistry(tmp_path))
    assert result["risk_score"] >= 60
    assert "user" not in result["preview"]
    assert any(flag["name"] == "User information before host" for flag in result["indicators"])
    assert lexical_features("https://[::1]/")["IP address as host"] == 1
    assert lexical_features("https://bücher.example")["Punycode or Unicode host"] == 1
    assert group_domain("a.b.example.co.in") == "example.co.in"
    assert model_url_features("https://www.example.org/a?x=1") == model_url_features("example.org")


def test_redaction_and_unicode(tmp_path):
    raw = "₹500. OTP: 382746 or PIN is 8891. Call +91-98765-43210. name@upi id@example.org https://example.org/secret"
    clean = sanitize(raw)
    for secret in ("382746", "8891", "98765", "name@upi", "id@example.org", "example.org", "secret"):
        assert secret not in clean
    assert "₹" in clean
    assert model_text("  ＵＲＧＥＮＴ \t ₹   hello ") == "urgent ₹ hello"
    result, _ = analyse("message", {"text": "नमस्ते ગુજરાતી 😊 ₹"}, ModelRegistry(tmp_path))
    assert "ગુજરાતી" in result["preview"]
    assert result["model_probability"] is None
    assert "unavailable" in result["model_status"]


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0, "low"), (29, "low"), (30, "moderate"), (59, "moderate"), (60, "high"), (80, "very high")],
)
def test_risk_bands(score, expected):
    assert score_band(score) == expected


@pytest.mark.parametrize(
    ("kind", "data", "category"),
    [
        (
            "job",
            {"description": "Pay an onboarding fee. Guaranteed job with no interview."},
            "Recruitment fraud",
        ),
        (
            "upi",
            {"text": "Approve the collect request to receive your refund immediately."},
            "UPI fraud",
        ),
        (
            "email",
            {
                "body": "Confirm your password or your account is blocked.",
                "sender": "Example Support <a@example.org>",
                "reply_to": "a@example.net",
                "headers": "Authentication-Results: dmarc=fail",
            },
            "Phishing",
        ),
        ("auto", {"text": "Approve collect request to receive a refund"}, "UPI fraud"),
    ],
)
def test_rule_scanners(kind, data, category, tmp_path):
    result, manifest = analyse(kind, data, ModelRegistry(tmp_path))
    assert manifest is None
    assert result["risk_score"] == min(100, sum(item["points"] for item in result["indicators"]))
    assert result["category"] == category
    assert not result["contributions"]


def test_actual_models_and_version_integrity(app, monkeypatch):
    root = configured_models()
    registry = ModelRegistry(root)
    for kind, payload in (
        ("message", {"text": "Claim your prize now!"}),
        ("url", {"url": "https://account-verify-991.invalid/login"}),
    ):
        result, manifest = analyse(kind, payload, registry)
        assert manifest["test"]["f1"] > 0.4
        assert len(manifest["checksum"]) == 64
        assert 0 <= result["model_probability"] <= 1
        assert result["contributions"]
        assert registry.get(kind) is registry.get(kind)
    app.extensions["scamshield_models"] = registry
    client = app.test_client()
    assert register(client, "trained").status_code == 302
    assert login(client, "trained").status_code == 302
    first = api(client, "POST", "/scans/message", {"text": "You won a prize", "save": True})
    assert first.status_code == 201
    assert first.json["data"]["model_version"]
    assert (
        api(client, "POST", "/scans/message", {"text": "Send me a letter", "save": True}).status_code
        == 201
    )
    assert len(client.get("/api/v1/models").json["data"]) in {2, 3, 4}


def test_untrusted_model_checksum_is_rejected(tmp_path, monkeypatch):
    import json

    metadata = {
        "scanner": "message",
        "checksum": "a" * 64,
        "file": "message-aaaaaaaaaaaaaaaa.joblib",
        "versions": {"sklearn": __import__("sklearn").__version__},
    }
    (tmp_path / "message.json").write_text(json.dumps(metadata))
    (tmp_path / metadata["file"]).write_bytes(b"integrity test fixture")
    monkeypatch.setattr(
        "joblib.load", lambda stream: pytest.fail("Checksum mismatch reached deserialization")
    )
    assert ModelRegistry(tmp_path).get("message") is None


def test_guest_web_result_pdf_and_no_record(app, client):
    result = form(
        client, "/scan/upi", text="OTP: 432187 <script>TEST</script> approve collect request for refund"
    )
    assert result.status_code == 200
    assert b"&lt;script&gt;" in result.data and b"432187" not in result.data
    token = input_value(result, "report")
    pdf = form(client, "/scan/report", report=token)
    assert pdf.status_code == 200 and pdf.mimetype == "application/pdf"
    assert pdf.data.startswith(b"%PDF")
    assert form(client, "/scan/report", report=token + "junk").status_code == 400
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Scan.id))) == 0


def test_saved_scan_ownership_csv_and_cascade(app, account):
    created = api(
        account,
        "POST",
        "/scans/job",
        {"description": "=Initial notice: onboarding fee due today. OTP: 839492.", "save": True},
    )
    assert created.status_code == 201
    scan_id = created.json["data"]["id"]
    assert created.json["data"]["risk_score"] == 64
    assert b"839492" not in created.data
    client_two = app.test_client()
    register(client_two, "another_user")
    login(client_two, "another_user")
    assert client_two.get(f"/history/{scan_id}").status_code == 404
    assert client_two.get(f"/history/{scan_id}/pdf").status_code == 404
    assert api(client_two, "DELETE", f"/scans/{scan_id}").status_code == 404
    assert (
        api(
            client_two, "POST", "/feedback", {"scan_id": scan_id, "feedback_type": "correct"}
        ).status_code
        == 404
    )
    assert account.get("/api/v1/dashboard").json["data"]["total"] == 1
    assert account.get("/api/v1/scans?q=Initial&risk=high").json["data"]["total"] == 1
    assert account.get("/api/v1/scans?q=nomatch").json["data"]["total"] == 0
    assert account.get("/api/v1/scans?from=not-a-date").status_code == 400
    assert account.get(f"/api/v1/scans/{scan_id}").json["data"]["id"] == scan_id
    assert account.get(f"/history/{scan_id}/pdf").data.startswith(b"%PDF")
    assert b"'=Initial notice" in account.get("/history/export.csv").data
    assert (
        api(account, "POST", "/feedback", {"scan_id": scan_id, "feedback_type": "correct"}).status_code
        == 201
    )
    assert api(account, "DELETE", f"/scans/{scan_id}").status_code == 200
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(ScanIndicator.id))) == 0
        assert db.session.scalar(db.select(db.func.count(Feedback.id))) == 0


def test_history_ist_and_delete_all(account):
    from datetime import date

    utc = local_midnight(date(2026, 12, 17)).replace(tzinfo=UTC)
    assert utc.isoformat() == "2026-12-16T18:30:00+00:00"
    assert form(account, "/scan/job", description="Interview tomorrow", save="yes").status_code == 303
    assert account.get("/history").status_code == 200
    assert form(account, "/history/clear", confirm="DELETE").status_code == 302
    assert account.get("/api/v1/scans").json["data"]["total"] == 0


def test_account_deletion_cascades(app, account):
    from app.models import User

    api(account, "POST", "/scans/upi", {"text": "Check the card", "save": True})
    assert (
        form(
            account, "/profile", action="delete", current_password=PASSWORD, confirm="DELETE"
        ).status_code
        == 302
    )
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Scan.id))) == 0
        assert db.session.scalar(db.select(db.func.count(User.id))) == 0
