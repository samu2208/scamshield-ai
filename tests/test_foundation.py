from app import create_app


def test_health_and_secure_headers():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "TRUSTED_HOSTS": ["localhost"],
        }
    )
    response = app.test_client().get("/health")
    assert response.json == {"status": "ok"}
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
