"""Member 1 (bonus, slide 7): login, a role per project, 403 for actions a role cannot do."""
from datetime import UTC, datetime, timedelta

import pytest

from devtrack.access import RULES, allowed_roles, project_from_url
from devtrack.auth import _safe_next
from devtrack.db import db
from devtrack.models import Project, ProjectMember, User

from .conftest import PASSWORD


def _register(client, username, password=PASSWORD, confirm=None):
    return client.post("/register", data={"username": username, "password": password,
                                          "confirm": password if confirm is None else confirm})


def _login(client, username, password=PASSWORD, next_url=None):
    url = "/login" + (f"?next={next_url}" if next_url else "")
    return client.post(url, data={"username": username, "password": password})


# ---------- logging in ----------

def test_pages_need_login_but_health_checks_do_not(app):
    anonymous = app.test_client()
    resp = anonymous.get("/projects")
    assert resp.status_code == 302 and "/login?next=/projects" in resp.headers["Location"]
    assert anonymous.post("/projects/new", data={"name": "x"}).status_code == 302
    for url in ("/healthz", "/readyz", "/login", "/register"):
        assert anonymous.get(url).status_code == 200


def test_register_log_out_and_log_in(app):
    c = app.test_client()
    assert c.get("/register").status_code == 200
    resp = _register(c, "alice")
    assert resp.status_code == 302
    assert "alice" in c.get("/projects").get_data(as_text=True)
    assert c.post("/logout").status_code == 302
    assert c.get("/projects").status_code == 302           # logged out again
    resp = _login(c, "alice")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/projects")
    with app.app_context():
        user = db.session.query(User).filter_by(username="alice").one()
        assert user.password_hash != PASSWORD and PASSWORD not in user.password_hash


def test_register_checks_its_fields(app, client):
    c = app.test_client()
    assert "Username must be" in _register(c, "a!").get_data(as_text=True)
    assert "at least 8 characters" in _register(c, "bob", "short").get_data(as_text=True)
    assert "not the same" in _register(c, "bob", PASSWORD, "different1").get_data(as_text=True)
    resp = _register(c, "tester")                           # taken by the `client` fixture
    assert resp.status_code == 400 and "taken" in resp.get_data(as_text=True)


def test_wrong_password_does_not_say_whether_the_user_exists(app, client):
    c = app.test_client()
    unknown = _login(c, "nobody", "whatever1")
    wrong = _login(c, "tester", "whatever1")
    assert unknown.status_code == wrong.status_code == 401
    assert "Wrong username or password." in unknown.get_data(as_text=True)
    assert "Wrong username or password." in wrong.get_data(as_text=True)


def test_account_locks_after_five_wrong_passwords(app, client):
    c = app.test_client()
    for _ in range(5):
        assert _login(c, "tester", "wrongpass1").status_code == 401
    assert _login(c, "tester").status_code == 429           # even the right password waits
    with app.app_context():
        user = db.session.query(User).filter_by(username="tester").one()
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        db.session.commit()
    assert _login(c, "tester").status_code == 302           # lock is over


def test_login_only_redirects_inside_the_site(app, client):
    c = app.test_client()
    resp = _login(c, "tester", next_url="/projects/new")
    assert resp.headers["Location"].endswith("/projects/new")
    with app.test_request_context():
        assert _safe_next("https://evil.example") == "/projects"
        assert _safe_next("//evil.example") == "/projects"
        assert _safe_next("/\\evil.example") == "/projects"
        assert _safe_next(None) == "/projects"


def test_forms_from_other_websites_are_refused(client, make_project):
    resp = client.post("/projects/new", data={"name": "x"},
                       headers={"Origin": "https://evil.example"})
    assert resp.status_code == 403
    ok = client.post("/projects/new", data={"name": "x"}, headers={"Origin": "http://localhost"})
    assert ok.status_code == 302


def test_first_account_becomes_pm_of_projects_made_before_login(app):
    with app.app_context():
        db.session.add(Project(name="Made before login"))
        db.session.commit()
    first = app.test_client()
    _register(first, "first")
    assert "Made before login" in first.get("/projects").get_data(as_text=True)
    second = app.test_client()
    _register(second, "second")
    assert "Made before login" not in second.get("/projects").get_data(as_text=True)


# ---------- only members see a project ----------

def test_creator_is_pm_and_others_cannot_see_the_project(client, user_client, make_project):
    project_id = make_project("Secret project")
    outsider = user_client("outsider")
    assert "Secret project" not in outsider.get("/projects").get_data(as_text=True)
    for url in (f"/projects/{project_id}", f"/projects/{project_id}/dashboard",
                f"/projects/{project_id}/tests", f"/projects/{project_id}/members"):
        assert outsider.get(url).status_code == 404, url
    assert outsider.post(f"/projects/{project_id}/archive").status_code == 404
    assert "tester · PM" in client.get(f"/projects/{project_id}").get_data(as_text=True)


# ---------- the role table (slide 7: "A QA analyst cannot ... The API says 403") ----------

@pytest.fixture
def team(client, user_client, make_project, make_epic, make_requirement, make_test_case):
    """A project with a PM (tester), a BA (bella) and a QA (quinn), plus some data."""
    project_id = make_project()
    epic_id = make_epic(project_id)
    req_id = make_requirement(epic_id)
    test_id = make_test_case(project_id, steps=["Open page"])
    client.post(f"/projects/{project_id}/sprints/new",
                data={"name": "S1", "start_date": "2026-12-01", "end_date": "2026-12-14"})
    ba, qa = user_client("bella"), user_client("quinn")
    client.post(f"/projects/{project_id}/members", data={"username": "bella", "role": "BA"})
    client.post(f"/projects/{project_id}/members", data={"username": "quinn", "role": "QA"})
    return {"project": project_id, "epic": epic_id, "req": req_id, "test": test_id,
            "pm": client, "ba": ba, "qa": qa}


def _sprint_id(app):
    from devtrack.models import Sprint
    with app.app_context():
        return db.session.query(Sprint).one().id


def test_every_member_can_view_every_page(app, team):
    sprint = _sprint_id(app)
    pages = [f"/projects/{team['project']}", f"/projects/{team['project']}/requirements",
             f"/requirements/{team['req']}", f"/projects/{team['project']}/tests",
             f"/tests/{team['test']}", f"/projects/{team['project']}/sprints",
             f"/sprints/{sprint}", f"/projects/{team['project']}/dashboard",
             f"/projects/{team['project']}/members"]
    for who in ("pm", "ba", "qa"):
        for url in pages:
            assert team[who].get(url).status_code == 200, (who, url)
    assert "Test project" not in team["qa"].get("/projects").get_data(as_text=True)
    assert "Library App" in team["qa"].get("/projects").get_data(as_text=True)


def test_qa_cannot_edit_a_requirement_it_gets_403(team):
    resp = team["qa"].post(f"/requirements/{team['req']}/edit",
                           data={"title": "Changed by QA", "acceptance_criteria": "x"})
    assert resp.status_code == 403
    assert "QA analyst" in resp.get_data(as_text=True)
    assert team["qa"].get(f"/requirements/{team['req']}/edit").status_code == 403


def test_role_matrix(app, team):
    p, e, r, t = team["project"], team["epic"], team["req"], team["test"]
    sprint = _sprint_id(app)
    actions = {
        # action: (url, form data, roles allowed)
        "edit project": (f"/projects/{p}/edit", {"name": "Renamed"}, {"pm"}),
        "add epic": (f"/projects/{p}/epics", {"title": "E2", "priority": "Low"}, {"pm"}),
        "edit epic": (f"/epics/{e}/edit", {"title": "E1", "priority": "High"}, {"pm"}),
        "add requirement": (f"/epics/{e}/requirements/new",
                            {"title": "R2", "acceptance_criteria": "ok"}, {"pm", "ba"}),
        "edit requirement": (f"/requirements/{r}/edit",
                             {"title": "R1", "acceptance_criteria": "ok"}, {"pm", "ba"}),
        "add test": (f"/projects/{p}/tests/new", {"title": "T2"}, {"pm", "qa"}),
        "add step": (f"/tests/{t}/steps", {"action": "Click"}, {"pm", "qa"}),
        "link requirement": (f"/tests/{t}/links", {"requirement_id": r}, {"pm", "qa"}),
        "run test": (f"/tests/{t}/run", {"result": "Passed"}, {"pm", "qa"}),
        "create sprint": (f"/projects/{p}/sprints/new",
                          {"name": "S2", "start_date": "2026-12-15", "end_date": "2026-12-20"},
                          {"pm"}),
        "assign to sprint": (f"/sprints/{sprint}/requirements/{r}/assign", {}, {"pm"}),
        "sprint state": (f"/sprints/{sprint}/state", {"state": "Active"}, {"pm"}),
    }
    for name, (url, data, allowed) in actions.items():
        for who in ("ba", "qa", "pm"):     # PM last, so earlier refusals see unchanged data
            status = team[who].post(url, data=data).status_code
            if who in allowed:
                assert status != 403, (name, who, status)
            else:
                assert status == 403, (name, who, status)
    # archive last: an archived project is read-only for everyone
    for who in ("ba", "qa"):
        assert team[who].post(f"/projects/{p}/archive").status_code == 403
    assert team["pm"].post(f"/projects/{p}/archive").status_code == 302


def test_unlisted_pages_are_view_only_for_non_pm():
    assert allowed_roles("plans.project_detail", "GET") == {"PM", "BA", "QA"}
    assert allowed_roles("some.future_page", "POST") == {"PM"}
    assert allowed_roles("plans.requirement_edit", "GET") == RULES["plans.requirement_edit"]


def test_missing_items_still_give_404(team):
    assert team["pm"].get("/requirements/999").status_code == 404
    assert team["pm"].get("/projects/999/members").status_code == 404
    assert team["pm"].post("/projects/999/members", data={}).status_code == 404


def test_project_from_url_handles_every_kind_of_page(app, team):
    with app.app_context():
        assert project_from_url({}) is None
        assert project_from_url({"epic_id": team["epic"]}).id == team["project"]
        assert project_from_url({"requirement_id": team["req"]}).id == team["project"]
        assert project_from_url({"test_id": 999}) is None


# ---------- the members page ----------

def test_pm_adds_changes_and_removes_members(app, team):
    p, pm = team["project"], team["pm"]
    page = pm.get(f"/projects/{p}/members").get_data(as_text=True)
    assert "bella" in page and "Business analyst" in page and "Add a member" in page
    assert "Add a member" not in team["qa"].get(f"/projects/{p}/members").get_data(as_text=True)

    with app.app_context():
        bella = db.session.query(User).filter_by(username="bella").one().id
        tester = db.session.query(User).filter_by(username="tester").one().id
    assert pm.post(f"/projects/{p}/members/{bella}/role", data={"role": "QA"}).status_code == 302
    assert pm.post(f"/tests/{team['test']}/steps", data={"action": "x"}).status_code == 302
    assert team["ba"].post(f"/projects/{p}/tests/new", data={"title": "now QA"}).status_code == 302
    assert pm.post(f"/projects/{p}/members/{bella}/remove").status_code == 302
    assert team["ba"].get(f"/projects/{p}").status_code == 404      # bella is out

    errors = {
        "bad role": pm.post(f"/projects/{p}/members", data={"username": "quinn", "role": "X"}),
        "no such user": pm.post(f"/projects/{p}/members", data={"username": "ghost", "role": "QA"}),
        "already member": pm.post(f"/projects/{p}/members", data={"username": "quinn", "role": "BA"}),
        "bad new role": pm.post(f"/projects/{p}/members/{tester}/role", data={"role": "X"}),
        "last PM demoted": pm.post(f"/projects/{p}/members/{tester}/role", data={"role": "BA"}),
        "last PM removed": pm.post(f"/projects/{p}/members/{tester}/remove"),
    }
    for name, resp in errors.items():
        assert resp.status_code == 400, name
    assert "at least one PM" in errors["last PM removed"].get_data(as_text=True)
    assert pm.post(f"/projects/{p}/members/999/remove").status_code == 404
    assert team["qa"].post(f"/projects/{p}/members",
                           data={"username": "bella", "role": "PM"}).status_code == 403
    with app.app_context():
        assert db.session.query(ProjectMember).filter_by(project_id=p).count() == 2
