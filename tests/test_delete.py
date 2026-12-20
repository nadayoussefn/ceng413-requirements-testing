"""Member 1: delete projects, epics and requirements (always after a confirmation page)."""
import html
import io
import urllib.error

import pytest

from devtrack import storage
from devtrack.db import db
from devtrack.models import (
    Attachment,
    Epic,
    Project,
    ProjectMember,
    Requirement,
    Sprint,
    TestCase,
    TestRun,
    TestStep,
    requirement_test_case,
    sprint_requirement,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.fixture
def world(app, client, user_client, make_project, make_epic, make_requirement, make_test_case):
    """A project with an epic, 2 requirements, a linked test with a run, a sprint, a BA and a QA."""
    project_id = make_project("Library App")
    epic_id = make_epic(project_id, "Borrowing")
    req_id = make_requirement(epic_id, "Borrow max 3 books")
    other_req = make_requirement(epic_id, "Return a book")
    test_id = make_test_case(project_id, "Try a fourth borrow", steps=["Borrow"])
    client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    with app.app_context():
        step_id = db.session.query(TestStep).one().id
    assert client.post(f"/tests/{test_id}/run", data={f"step_{step_id}_result": "Failed"}).status_code == 302
    client.post(f"/projects/{project_id}/sprints/new",
                data={"name": "Sprint 1", "start_date": "2026-12-01", "end_date": "2026-12-14"})
    with app.app_context():
        sprint_id = db.session.query(Sprint).one().id
    client.post(f"/sprints/{sprint_id}/requirements/{req_id}/assign")
    ba, qa = user_client("bella"), user_client("quinn")
    client.post(f"/projects/{project_id}/members", data={"username": "bella", "role": "BA"})
    client.post(f"/projects/{project_id}/members", data={"username": "quinn", "role": "QA"})
    return {"project": project_id, "epic": epic_id, "req": req_id, "other_req": other_req,
            "test": test_id, "sprint": sprint_id, "pm": client, "ba": ba, "qa": qa}


def _count(app, model):
    with app.app_context():
        return db.session.query(model).count()


def _links(app, table):
    with app.app_context():
        return db.session.execute(db.select(table)).all()


# ---------- requirements ----------

def test_requirement_delete_asks_first(app, world):
    page = world["pm"].get(f"/requirements/{world['req']}/delete").get_data(as_text=True)
    assert "Delete this requirement?" in page and "This cannot be undone." in page
    assert f"REQ-{world['req']} Borrow max 3 books" in page
    assert f"TC-{world['test']}" in page and "Sprint 1" in page      # what stays is named
    assert _count(app, Requirement) == 2                             # the GET deletes nothing


def test_requirement_delete_keeps_tests_and_sprints(app, world):
    resp = world["pm"].post(f"/requirements/{world['req']}/delete", follow_redirects=True)
    assert resp.status_code == 200
    assert f"REQ-{world['req']} deleted." in resp.get_data(as_text=True)
    assert world["pm"].get(f"/requirements/{world['req']}").status_code == 404
    assert _count(app, Requirement) == 1
    assert _count(app, TestCase) == 1 and _count(app, Sprint) == 1   # they stay
    assert _links(app, requirement_test_case) == [] and _links(app, sprint_requirement) == []
    test_page = world["pm"].get(f"/tests/{world['test']}").get_data(as_text=True)
    assert "Borrow max 3 books" not in test_page


def test_requirement_page_shows_delete_to_pm_and_ba_only(world):
    url = f"/requirements/{world['req']}"
    assert "Delete requirement" in world["pm"].get(url).get_data(as_text=True)
    assert "Delete requirement" in world["ba"].get(url).get_data(as_text=True)
    assert "Delete requirement" not in world["qa"].get(url).get_data(as_text=True)


def test_ba_can_delete_a_requirement_but_qa_cannot(app, world):
    assert world["qa"].get(f"/requirements/{world['req']}/delete").status_code == 403
    assert world["qa"].post(f"/requirements/{world['req']}/delete").status_code == 403
    assert world["ba"].post(f"/requirements/{world['req']}/delete").status_code == 302
    assert _count(app, Requirement) == 1


# ---------- epics ----------

def test_epic_delete_asks_first_and_lists_its_requirements(app, world):
    page = world["pm"].get(f"/epics/{world['epic']}/delete").get_data(as_text=True)
    assert "Delete this epic?" in page and "2 requirements" in page
    assert f"REQ-{world['req']}, REQ-{world['other_req']}" in page
    assert _count(app, Epic) == 1


def test_epic_delete_removes_its_requirements_only(app, world):
    resp = world["pm"].post(f"/epics/{world['epic']}/delete", follow_redirects=True)
    assert 'Epic "Borrowing" deleted.' in html.unescape(resp.get_data(as_text=True))
    assert _count(app, Epic) == 0 and _count(app, Requirement) == 0
    assert _count(app, TestCase) == 1 and _count(app, TestRun) == 1  # test history stays
    assert _count(app, Sprint) == 1 and _links(app, sprint_requirement) == []
    assert world["pm"].get(f"/projects/{world['project']}").status_code == 200


def test_only_the_pm_deletes_epics(app, world):
    page = world["pm"].get(f"/projects/{world['project']}").get_data(as_text=True)
    assert f"/epics/{world['epic']}/delete" in page
    page = world["ba"].get(f"/projects/{world['project']}").get_data(as_text=True)
    assert f"/epics/{world['epic']}/delete" not in page
    assert world["ba"].post(f"/epics/{world['epic']}/delete").status_code == 403
    assert _count(app, Epic) == 1


def test_epic_delete_singular_words(app, client, make_project, make_epic):
    epic_id = make_epic(make_project())
    page = client.get(f"/epics/{epic_id}/delete").get_data(as_text=True)
    assert "0 requirements" in page


# ---------- projects ----------

def test_project_delete_asks_first_with_counts(app, world):
    page = world["pm"].get(f"/projects/{world['project']}/delete").get_data(as_text=True)
    assert "Delete this project?" in page and "Library App" in page
    for words in ("1 epic", "2 requirements", "1 test case", "1 sprint", "use Archive instead"):
        assert words in page
    assert _count(app, Project) == 1


def test_project_delete_removes_everything_in_it(app, world, make_project):
    keep = make_project("Other project")
    resp = world["pm"].post(f"/projects/{world['project']}/delete", follow_redirects=True)
    page = html.unescape(resp.get_data(as_text=True))
    assert 'Project "Library App" deleted.' in page and "Other project" in page
    assert world["pm"].get(f"/projects/{world['project']}").status_code == 404
    for model in (Epic, Requirement, TestCase, TestStep, TestRun, Sprint):
        assert _count(app, model) == 0
    assert _links(app, requirement_test_case) == [] and _links(app, sprint_requirement) == []
    with app.app_context():
        assert [p.id for p in db.session.query(Project).all()] == [keep]
        assert db.session.query(ProjectMember).filter_by(project_id=world["project"]).count() == 0


def test_only_the_pm_deletes_a_project(app, world):
    assert "Delete</a>" in world["pm"].get(f"/projects/{world['project']}").get_data(as_text=True)
    for who in ("ba", "qa"):
        assert "Delete</a>" not in world[who].get(f"/projects/{world['project']}").get_data(as_text=True)
        assert world[who].post(f"/projects/{world['project']}/delete").status_code == 403
    assert _count(app, Project) == 1


def test_an_archived_project_can_be_deleted_but_not_its_parts(app, world):
    world["pm"].post(f"/projects/{world['project']}/archive")
    page = world["pm"].get(f"/projects/{world['project']}").get_data(as_text=True)
    assert "Restore" in page and f"/epics/{world['epic']}/delete" not in page
    assert world["pm"].post(f"/epics/{world['epic']}/delete").status_code == 409
    assert world["pm"].post(f"/requirements/{world['req']}/delete").status_code == 409
    assert world["pm"].post(f"/projects/{world['project']}/delete").status_code == 302
    assert _count(app, Project) == 0


def test_delete_of_a_missing_item_is_404(world):
    for url in ("/projects/999/delete", "/epics/999/delete", "/requirements/999/delete"):
        assert world["pm"].get(url).status_code == 404


def test_members_page_lists_the_delete_rights(world):
    page = world["pm"].get(f"/projects/{world['project']}/members").get_data(as_text=True)
    assert "Edit, archive or delete the project" in page
    assert "Create, edit and delete epics" in page


# ---------- evidence files go too ----------

def test_deleting_a_project_or_test_removes_its_evidence_files(app, world, monkeypatch):
    files, removed = {}, []
    monkeypatch.setattr(storage, "configured", lambda: True)
    monkeypatch.setattr(storage, "put_object", lambda key, data, ct: files.__setitem__(key, data))
    monkeypatch.setattr(storage, "delete_objects", lambda keys: removed.extend(keys))
    with app.app_context():
        run_id = db.session.query(TestRun).one().id
    world["pm"].post(f"/runs/{run_id}/evidence", data={"file": (io.BytesIO(PNG), "a.png")},
                     content_type="multipart/form-data")
    key = next(iter(files))
    world["pm"].post(f"/projects/{world['project']}/delete")
    assert removed == [key] and _count(app, Attachment) == 0


def test_deleting_a_test_case_removes_its_evidence_files(app, world, monkeypatch):
    files, removed = {}, []
    monkeypatch.setattr(storage, "configured", lambda: True)
    monkeypatch.setattr(storage, "put_object", lambda key, data, ct: files.__setitem__(key, data))
    monkeypatch.setattr(storage, "delete_objects", lambda keys: removed.extend(keys))
    with app.app_context():
        run_id = db.session.query(TestRun).one().id
    world["pm"].post(f"/runs/{run_id}/evidence", data={"file": (io.BytesIO(PNG), "a.png")},
                     content_type="multipart/form-data")
    world["pm"].post(f"/tests/{world['test']}/delete")
    assert removed == list(files) and _count(app, Attachment) == 0


# ---------- storage.delete_objects ----------

@pytest.fixture
def rustfs_env(monkeypatch):
    for key, value in {"ENDPOINT": "rustfs", "PORT": "9000", "USE_SSL": "false",
                       "ACCESS_KEY": "AKIDTEST", "SECRET_KEY": "secret-test",
                       "BUCKET": "evidence"}.items():
        monkeypatch.setenv(f"RUSTFS_{key}", value)


class _Resp:
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b""


def test_delete_objects_is_best_effort(rustfs_env, monkeypatch):
    answers = [204, 404, 500, "down"]
    urls = []

    def fake(request, timeout):
        assert request.get_method() == "DELETE"
        urls.append(request.full_url)
        answer = answers.pop(0)
        if answer == "down":
            raise OSError("no route")
        if answer >= 400:
            raise urllib.error.HTTPError(request.full_url, answer, "err", {}, io.BytesIO(b""))
        return _Resp()

    monkeypatch.setattr(storage.urllib.request, "urlopen", fake)
    assert storage.delete_objects(["a", "b", "c", "d"]) == 2       # 204 and 404 count as gone
    assert urls[0] == "http://rustfs:9000/evidence/a" and len(urls) == 4


def test_delete_objects_does_nothing_without_storage_or_keys(monkeypatch):
    monkeypatch.setattr(storage, "configured", lambda: False)
    assert storage.delete_objects(["a"]) == 0
    monkeypatch.setattr(storage, "configured", lambda: True)
    assert storage.delete_objects([]) == 0
