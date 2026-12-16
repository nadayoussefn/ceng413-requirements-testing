"""Member 1: demo accounts (manager / analyst / tester) in a "Demo project", from DEMO_PASSWORD."""
import pytest

from devtrack import create_app
from devtrack.db import db
from devtrack.demo import seed_demo_accounts
from devtrack.models import Project, ProjectMember, User

DEMO_PW = "demo-password-for-tests"


@pytest.fixture
def demo_app(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", DEMO_PW)
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                      "SECRET_KEY": "test-only"})
    yield app
    with app.app_context():
        db.drop_all()


def _login(app, username, password=DEMO_PW):
    c = app.test_client()
    resp = c.post("/login", data={"username": username, "password": password})
    return c, resp


def _roles(app):
    with app.app_context():
        project = db.session.query(Project).filter_by(name="Demo project").one()
        return project.id, {m.user.username: m.role for m in project.members}


def test_no_demo_accounts_without_the_secret(app, monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with app.app_context():
        assert seed_demo_accounts() is False
        assert db.session.query(User).filter_by(username="manager").first() is None
    assert "Demo accounts" not in app.test_client().get("/login").get_data(as_text=True)


def test_too_short_demo_password_is_ignored(app, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "short")
    with app.app_context():
        assert seed_demo_accounts() is False


def test_demo_accounts_have_one_role_each(demo_app):
    _project_id, roles = _roles(demo_app)
    assert roles == {"manager": "PM", "analyst": "BA", "tester": "QA"}
    page = demo_app.test_client().get("/login").get_data(as_text=True)
    assert "Demo accounts" in page and "manager" in page and "QA analyst" in page
    assert DEMO_PW not in page                               # never show the password

    for username in ("manager", "analyst", "tester"):
        client, resp = _login(demo_app, username)
        assert resp.status_code == 302, username
        assert "Demo project" in client.get("/projects").get_data(as_text=True)


def test_demo_roles_work_like_the_slides(demo_app):
    project_id, _ = _roles(demo_app)
    manager, _ = _login(demo_app, "manager")
    analyst, _ = _login(demo_app, "analyst")
    tester, _ = _login(demo_app, "tester")
    assert manager.post(f"/projects/{project_id}/epics",
                        data={"title": "Borrowing", "priority": "High"}).status_code == 302
    with demo_app.app_context():
        epic_id = db.session.get(Project, project_id).epics[0].id
    resp = analyst.post(f"/epics/{epic_id}/requirements/new",
                        data={"title": "Borrow max 3 books", "acceptance_criteria": "4th refused"})
    assert resp.status_code == 302
    requirement_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
    assert tester.post(f"/projects/{project_id}/tests/new",
                       data={"title": "Fourth borrow"}).status_code == 302
    # slide 7: a QA analyst cannot change a requirement -> 403
    assert tester.post(f"/requirements/{requirement_id}/edit",
                       data={"title": "x", "acceptance_criteria": "y"}).status_code == 403


def test_running_again_adds_nothing_and_updates_the_password(demo_app, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "a-new-demo-password")
    with demo_app.app_context():
        assert seed_demo_accounts() is True
        assert db.session.query(User).count() == 3
        assert db.session.query(Project).filter_by(name="Demo project").count() == 1
        assert db.session.query(ProjectMember).count() == 3
    assert _login(demo_app, "tester", DEMO_PW)[1].status_code == 401
    assert _login(demo_app, "tester", "a-new-demo-password")[1].status_code == 302


def test_seed_fixes_a_changed_role_and_adopts_old_projects(demo_app):
    with demo_app.app_context():
        tester = db.session.query(User).filter_by(username="tester").one()
        member = db.session.query(ProjectMember).filter_by(user_id=tester.id).one()
        member.role = "PM"
        db.session.add(Project(name="Made before login"))
        db.session.commit()
        seed_demo_accounts()
        assert db.session.query(ProjectMember).filter_by(user_id=tester.id).one().role == "QA"
        old = db.session.query(Project).filter_by(name="Made before login").one()
        assert [(m.user.username, m.role) for m in old.members] == [("manager", "PM")]
