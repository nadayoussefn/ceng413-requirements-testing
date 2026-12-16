"""DevTrack: tracks requirements, sprints and tests."""
"""DevTrack: tracks requirements, sprints and tests."""
import os
import secrets

from flask import Flask, redirect, url_for

from .db import db


def database_url():
    """Read the database address from the environment (never from code).

    VibeHub gives a PostgreSQL URL. Without one (on your laptop) we use a
    local SQLite file so you can run the app with no setup.
    """
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        if os.environ.get("KUBERNETES_SERVICE_HOST"):
            # On VibeHub (Kubernetes) a local file would be lost on every
            # restart, so refuse to start instead of losing data quietly.
            raise RuntimeError(
                "DATABASE_URL is not set. Link the PostgreSQL component to this service in VibeHub."
            )
        return "sqlite:///devtrack-local.db"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def create_app(config=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url()
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    # Session cookie: not readable by JavaScript, not sent with forms from other sites,
    # and only over https when running on VibeHub (Kubernetes).
    # Uploads (evidence files) are at most 5 MB; anything bigger than 6 MB is refused (413).
    app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("KUBERNETES_SERVICE_HOST"))
    if config:
        app.config.update(config)

    db.init_app(app)

    from . import access, ai, auth, dashboard, evidence, health, plans, sprints, testing

    app.register_blueprint(health.bp)
    app.register_blueprint(auth.bp)  # login check runs first
    app.register_blueprint(access.bp)  # then the project role check
    app.register_blueprint(plans.bp)
    app.register_blueprint(testing.bp)
    app.register_blueprint(sprints.bp)
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(evidence.bp)
    app.register_blueprint(ai.bp)

    @app.route("/")
    def home():
        return redirect(url_for("plans.project_list"))

    with app.app_context():
        from . import models  # noqa: F401  (registers the tables)
        from .schema import add_missing_columns

        db.create_all()
        add_missing_columns(db.engine)
        from .demo import seed_demo_accounts

        seed_demo_accounts()  # only when DEMO_PASSWORD is set

    return app
