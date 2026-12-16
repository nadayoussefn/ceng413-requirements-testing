"""Shared test setup: every test gets a fresh, empty in-memory database."""
import pytest

from devtrack import create_app
from devtrack.db import db


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                      "SECRET_KEY": "test-only"})
    yield app
    with app.app_context():
        db.drop_all()


PASSWORD = "password123"


def _signed_in(app, username):
    """A test client with its own cookies, signed up and logged in as `username`."""
    c = app.test_client()
    resp = c.post("/register", data={"username": username, "password": PASSWORD,
                                     "confirm": PASSWORD})
    assert resp.status_code == 302
    return c


@pytest.fixture
def client(app):
    """Every test runs as a logged-in user called "tester" (the PM of projects it creates)."""
    return _signed_in(app, "tester")


@pytest.fixture
def user_client(app):
    """More logged-in users: alice = user_client("alice")."""
    return lambda username: _signed_in(app, username)


@pytest.fixture
def make_project(client):
    def _make(name="Library App", description="Books"):
        resp = client.post("/projects/new", data={"name": name, "description": description})
        assert resp.status_code == 302
        return int(resp.headers["Location"].rstrip("/").split("/")[-1])
    return _make


@pytest.fixture
def make_epic(client, app):
    def _make(project_id, title="Borrowing", priority="High"):
        resp = client.post(f"/projects/{project_id}/epics",
                           data={"title": title, "priority": priority})
        assert resp.status_code == 302
        from devtrack.models import Epic
        with app.app_context():
            return db.session.query(Epic).order_by(Epic.id.desc()).first().id
    return _make


@pytest.fixture
def make_test_case(client):
    """Member 2: create a test case (with optional steps) and return its id."""
    def _make(project_id, title="Try a fourth borrow", steps=()):
        resp = client.post(f"/projects/{project_id}/tests/new", data={"title": title})
        assert resp.status_code == 302
        test_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
        for action in steps:
            client.post(f"/tests/{test_id}/steps", data={"action": action, "expected_result": "ok"})
        return test_id
    return _make


@pytest.fixture
def make_requirement(client):
    def _make(epic_id, title="Borrow max 3 books", criteria="Fourth borrow is refused"):
        resp = client.post(f"/epics/{epic_id}/requirements/new",
                           data={"title": title, "acceptance_criteria": criteria})
        assert resp.status_code == 302
        return int(resp.headers["Location"].rstrip("/").split("/")[-1])
    return _make
