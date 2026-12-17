import logging
from datetime import UTC
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import Flask, g, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import settings
from .extensions import csrf, db, limiter, login, migrate


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_mapping(settings())
    app.config.update(overrides or {})
    if not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("Set DATABASE_URL in .env before starting the application.")
    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    app.logger.setLevel(app.config["LOG_LEVEL"])
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    db.init_app(app)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        from sqlalchemy import event

        with app.app_context():

            @event.listens_for(db.engine, "connect")
            def sqlite_foreign_keys(connection, _record):
                connection.execute("PRAGMA foreign_keys=ON")

    migrate.init_app(app, db)
    login.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    @app.before_request
    def request_id():
        g.request_id = uuid4().hex

    @app.after_request
    def security_headers(response):
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                "object-src 'none'; base-uri 'none'; form-action 'self'",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Cache-Control": "no-store",
            }
        )
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.template_filter("ist")
    def ist(value):
        return (
            value.replace(tzinfo=UTC)
            .astimezone(ZoneInfo("Asia/Kolkata"))
            .strftime("%d %b %Y, %H:%M IST")
        )

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(500)
    @app.errorhandler(404)
    @app.errorhandler(403)
    @app.errorhandler(405)
    @app.errorhandler(400)
    @app.errorhandler(413)
    @app.errorhandler(429)
    def handle_error(error):
        if request.path.startswith("/api/"):
            return jsonify(
                success=False,
                data=None,
                error=error.name,
                request_id=getattr(g, "request_id", uuid4().hex),
            ), error.code
        return render_template("error.html", error=error), error.code

    from .blueprints.admin import bp as admin
    from .blueprints.api import bp as api
    from .blueprints.auth import bp as auth
    from .blueprints.auth import create_admin
    from .blueprints.dashboard import bp as dashboard
    from .blueprints.main import bp as main
    from .blueprints.scanner import bp as scanner
    from .commands import seed_demo
    from .services.inference import ModelRegistry

    app.extensions["scamshield_models"] = ModelRegistry(app.config["MODEL_DIRECTORY"])
    for blueprint in (main, auth, scanner, dashboard, admin, api):
        app.register_blueprint(blueprint)
    app.cli.add_command(create_admin)
    app.cli.add_command(seed_demo)
    return app
