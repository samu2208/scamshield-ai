import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def settings():
    load_dotenv(ROOT / ".env")
    environment = os.getenv("APP_ENV", "development")
    if environment not in {"development", "production"}:
        raise RuntimeError("APP_ENV must be development or production.")
    production = environment == "production"
    secret = os.getenv("SECRET_KEY") or ""
    database = os.getenv("DATABASE_URL") or ""
    storage = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    hosts = os.getenv("TRUSTED_HOSTS", "127.0.0.1,localhost")
    if production and (
        len(secret) < 32
        or not database.startswith("mysql+")
        or storage == "memory://"
        or not hosts.strip()
    ):
        raise RuntimeError("Configure a strong secret, MySQL, trusted hosts and shared rate limiting.")
    return {
        "SECRET_KEY": secret or secrets.token_hex(32),
        "SQLALCHEMY_DATABASE_URI": database or None,
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True, "pool_recycle": 1500},
        "MAX_CONTENT_LENGTH": int(os.getenv("MAX_CONTENT_LENGTH", "65536")),
        "MODEL_DIRECTORY": ROOT / os.getenv("MODEL_DIRECTORY", "ml/artifacts"),
        "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO"),
        "RATELIMIT_STORAGE_URI": storage,
        "SESSION_COOKIE_SECURE": production,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_REFRESH_EACH_REQUEST": False,
        "PERMANENT_SESSION_LIFETIME": 28800,
        "TRUSTED_HOSTS": [host.strip() for host in hosts.split(",") if host.strip()],
        "TRUST_PROXY": os.getenv("TRUST_PROXY") == "1",
    }
