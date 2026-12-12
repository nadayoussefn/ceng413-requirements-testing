import os

import pytest

from devtrack import database_url


def test_healthz(client):
    assert client.get("/healthz").json == {"status": "healthy"}
    assert client.get("/health").status_code == 200


def test_readyz_checks_database(client):
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json == {"status": "ready"}


def test_home_redirects_to_projects(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/projects")


def test_database_url_from_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    assert database_url().startswith("sqlite:///")
    monkeypatch.setenv("DATABASE_URL", "postgres://u@db:5432/app")
    assert database_url() == "postgresql+psycopg://u@db:5432/app"
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@db:5432/app")
    assert database_url() == "postgresql+psycopg://u@db:5432/app"
    assert "DATABASE_URL" in os.environ


def test_database_url_required_on_vibehub(monkeypatch):
    """On VibeHub (Kubernetes) the app must not fall back to a local SQLite file."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        database_url()
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@db:5432/app")
    assert database_url() == "postgresql+psycopg://u@db:5432/app"


def test_readyz_reports_database_down(client, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from devtrack.db import db

    def broken(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr(db.session, "execute", broken)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.json == {"status": "not ready"}
