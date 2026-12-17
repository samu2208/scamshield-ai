import re
from pathlib import Path

import pytest

from app import create_app
from app.extensions import db

PASSWORD = "correct-battery-test-12"


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-only-session-key",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'scamshield-test.sqlite'}",
            "TRUSTED_HOSTS": ["localhost"],
            "MODEL_DIRECTORY": tmp_path / "models",
        }
    )
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client):
    return client.get("/api/v1/session").json["data"]["csrf_token"]


def form(client, path, **fields):
    return client.post(path, data={"csrf_token": csrf(client), **fields})


def api(client, method, path, data=None):
    return client.open(f"/api/v1{path}", method=method, json=data, headers={"X-CSRFToken": csrf(client)})


def register(client, username, password=PASSWORD):
    return form(
        client, "/register", username=username, email=f"{username}@example.org", password=password
    )


def login(client, username, password=PASSWORD):
    return form(client, "/login", email=f"{username}@example.org", password=password)


@pytest.fixture
def account(client):
    assert register(client, "scanner").status_code == 302
    assert login(client, "scanner").status_code == 302
    return client


@pytest.fixture
def admin(app):
    result = app.test_cli_runner().invoke(
        args=[
            "create-admin",
            "--email",
            "moderator@example.org",
            "--username",
            "moderator",
            "--password",
            PASSWORD,
        ],
    )
    assert result.exit_code == 0, result.output
    client = app.test_client()
    assert login(client, "moderator").status_code == 302
    return client


def configured_models():
    root = Path(__file__).resolve().parents[1] / "ml/artifacts"
    if not all((root / f"{scanner}.json").exists() for scanner in ("message", "url")):
        pytest.skip("Train the real model artifacts to run the local inference integration tests.")
    return root


def input_value(response, name):
    match = re.search(rf'name="{name}" value="([^"]+)"', response.get_data(as_text=True))
    assert match, name
    return match.group(1)
