"""Member 2: FR-09..13 and FR-18..20 (test cases, steps, links, copies, runs, statuses)."""
from sqlalchemy import create_engine, inspect, text

from devtrack.db import db
from devtrack.models import Requirement, TestCase, TestRun, TestStep, requirement_status
from devtrack.schema import add_missing_columns


def _steps(app, test_id):
    with app.app_context():
        return [s.action for s in db.session.get(TestCase, test_id).steps]


def _run(client, test_id, data):
    return client.post(f"/tests/{test_id}/run", data=data)


# ---------- FR-09: test cases ----------

def test_fr09_create_test_case(client, make_project, make_test_case):
    project_id = make_project()
    assert client.get(f"/projects/{project_id}/tests/new").status_code == 200
    test_id = make_test_case(project_id, "Fourth borrow is refused")
    assert "Fourth borrow is refused" in client.get(f"/tests/{test_id}").get_data(as_text=True)
    listing = client.get(f"/projects/{project_id}/tests").get_data(as_text=True)
    assert f"TC-{test_id}" in listing and "Not Run" in listing


def test_fr09_title_is_required(client, make_project):
    resp = client.post(f"/projects/{make_project()}/tests/new", data={"title": " "})
    assert resp.status_code == 400
    assert "Title is required" in resp.get_data(as_text=True)


def test_fr09_edit_test_case(client, make_project, make_test_case):
    test_id = make_test_case(make_project())
    assert client.get(f"/tests/{test_id}/edit").status_code == 200
    resp = client.post(f"/tests/{test_id}/edit",
                       data={"title": "New title", "preconditions": "Member has 3 books"})
    assert resp.status_code == 302
    page = client.get(f"/tests/{test_id}").get_data(as_text=True)
    assert "New title" in page and "Member has 3 books" in page
    assert client.post(f"/tests/{test_id}/edit", data={"title": ""}).status_code == 400


def test_fr09_delete_test_case(client, app, make_project, make_test_case):
    project_id = make_project()
    test_id = make_test_case(project_id, steps=["Open page"])
    _run(client, test_id, {f"step_{_step_ids(app, test_id)[0]}_result": "Passed"})
    resp = client.post(f"/tests/{test_id}/delete")
    assert resp.status_code == 302
    assert client.get(f"/tests/{test_id}").status_code == 404
    with app.app_context():
        assert db.session.query(TestStep).count() == 0
        assert db.session.query(TestRun).count() == 0


def test_fr09_tests_belong_to_their_project(client, make_project, make_test_case):
    first, second = make_project("A"), make_project("B")
    make_test_case(second, "Only in B")
    assert "Only in B" not in client.get(f"/projects/{first}/tests").get_data(as_text=True)
    assert "No test cases yet" in client.get(f"/projects/{first}/tests").get_data(as_text=True)


def test_project_page_links_to_test_cases(client, make_project):
    project_id = make_project()
    assert f"/projects/{project_id}/tests" in client.get(f"/projects/{project_id}").get_data(as_text=True)


# ---------- FR-10: links to requirements ----------

def test_fr10_link_and_unlink_requirement(client, make_project, make_epic, make_requirement,
                                          make_test_case):
    project_id = make_project()
    req_id = make_requirement(make_epic(project_id), "Borrow max 3 books")
    test_id = make_test_case(project_id, "Fourth borrow is refused")

    assert client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id}).status_code == 302
    # linking twice changes nothing
    client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    assert "Borrow max 3 books" in client.get(f"/tests/{test_id}").get_data(as_text=True)
    req_page = client.get(f"/requirements/{req_id}").get_data(as_text=True)
    assert "Fourth borrow is refused" in req_page and f"/tests/{test_id}" in req_page

    assert client.post(f"/tests/{test_id}/links/{req_id}/delete").status_code == 302
    assert "No tests are linked" in client.get(f"/requirements/{req_id}").get_data(as_text=True)
    # unlinking something that is not linked is harmless
    assert client.post(f"/tests/{test_id}/links/{req_id}/delete").status_code == 302


def test_fr10_cannot_link_requirement_from_another_project(client, make_project, make_epic,
                                                           make_requirement, make_test_case):
    other_req = make_requirement(make_epic(make_project("Other")))
    test_id = make_test_case(make_project("Mine"))
    resp = client.post(f"/tests/{test_id}/links", data={"requirement_id": other_req})
    assert resp.status_code == 400
    assert "Choose a requirement from this project" in resp.get_data(as_text=True)
    assert client.post(f"/tests/{test_id}/links", data={"requirement_id": "x"}).status_code == 400


# ---------- FR-11: ordered steps ----------

def _step_ids(app, test_id):
    with app.app_context():
        return [s.id for s in db.session.get(TestCase, test_id).steps]


def test_fr11_steps_keep_their_order(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["Log in", "Borrow 3 books", "Borrow a fourth"])
    assert _steps(app, test_id) == ["Log in", "Borrow 3 books", "Borrow a fourth"]
    page = client.get(f"/tests/{test_id}").get_data(as_text=True)
    assert page.index("Log in") < page.index("Borrow 3 books") < page.index("Borrow a fourth")


def test_fr11_step_action_is_required(client, make_project, make_test_case):
    test_id = make_test_case(make_project())
    resp = client.post(f"/tests/{test_id}/steps", data={"action": ""})
    assert resp.status_code == 400
    assert "Action is required" in resp.get_data(as_text=True)


def test_fr11_move_steps_up_and_down(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["A", "B", "C"])
    a, b, c = _step_ids(app, test_id)
    client.post(f"/steps/{c}/move", data={"direction": "up"})
    assert _steps(app, test_id) == ["A", "C", "B"]
    client.post(f"/steps/{a}/move", data={"direction": "down"})
    assert _steps(app, test_id) == ["C", "A", "B"]
    # moving past the ends does nothing
    client.post(f"/steps/{c}/move", data={"direction": "up"})
    client.post(f"/steps/{b}/move", data={"direction": "down"})
    assert _steps(app, test_id) == ["C", "A", "B"]


def test_fr11_edit_and_delete_step_renumbers(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["A", "B", "C"])
    a, b, _ = _step_ids(app, test_id)
    assert client.get(f"/steps/{b}/edit").status_code == 200
    assert client.post(f"/steps/{b}/edit", data={"action": ""}).status_code == 400
    client.post(f"/steps/{b}/edit", data={"action": "B2", "expected_result": "shown"})
    assert _steps(app, test_id) == ["A", "B2", "C"]
    client.post(f"/steps/{a}/delete")
    with app.app_context():
        steps = db.session.get(TestCase, test_id).steps
        assert [(s.position, s.action) for s in steps] == [(1, "B2"), (2, "C")]


# ---------- FR-12: copy ----------

def test_fr12_copy_test_case(client, app, make_project, make_epic, make_requirement,
                             make_test_case):
    project_id = make_project()
    req_id = make_requirement(make_epic(project_id))
    test_id = make_test_case(project_id, "Original", steps=["Step one", "Step two"])
    client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    _run(client, test_id, {f"step_{i}_result": "Passed" for i in _step_ids(app, test_id)})

    resp = client.post(f"/tests/{test_id}/copy")
    assert resp.status_code == 302
    copy_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
    assert copy_id != test_id
    with app.app_context():
        copy = db.session.get(TestCase, copy_id)
        assert copy.title == "Copy of Original"
        assert [s.action for s in copy.steps] == ["Step one", "Step two"]
        assert [r.id for r in copy.requirements] == [req_id]
        assert copy.runs == [] and copy.status == "Not Run"   # history is not copied
        # the original keeps its own steps
        assert len(db.session.get(TestCase, test_id).steps) == 2


# ---------- FR-13 and FR-18: runs and test status ----------

def test_fr13_run_with_steps_all_passed(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["A", "B"])
    a, b = _step_ids(app, test_id)
    assert client.get(f"/tests/{test_id}/run").status_code == 200
    resp = _run(client, test_id, {f"step_{a}_result": "Passed", f"step_{b}_result": "Passed",
                                  f"step_{b}_actual": "as expected", "executed_by": "Member 2",
                                  "notes": "first run"})
    assert resp.status_code == 302
    run_page = client.get(resp.headers["Location"]).get_data(as_text=True)
    assert "as expected" in run_page and "Member 2" in run_page
    with app.app_context():
        test = db.session.get(TestCase, test_id)
        assert test.status == "Passed"
        assert [s.result for s in test.latest_run.step_results] == ["Passed", "Passed"]


def test_fr18_failed_step_fails_the_run_and_blocked_blocks_it(client, app, make_project,
                                                             make_test_case):
    test_id = make_test_case(make_project(), steps=["A", "B"])
    a, b = _step_ids(app, test_id)
    _run(client, test_id, {f"step_{a}_result": "Blocked", f"step_{b}_result": "Failed"})
    with app.app_context():
        assert db.session.get(TestCase, test_id).status == "Failed"
    _run(client, test_id, {f"step_{a}_result": "Passed", f"step_{b}_result": "Blocked"})
    with app.app_context():
        assert db.session.get(TestCase, test_id).status == "Blocked"


def test_fr13_every_step_needs_a_result(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["A", "B"])
    a, _ = _step_ids(app, test_id)
    resp = _run(client, test_id, {f"step_{a}_result": "Passed"})
    assert resp.status_code == 400
    assert "Choose Passed, Failed or Blocked for step 2" in resp.get_data(as_text=True)
    resp = _run(client, test_id, {f"step_{a}_result": "Passed", "executed_by": "x" * 121})
    assert resp.status_code == 400
    resp = _run(client, test_id, {f"step_{a}_actual": "x" * 2001})
    assert "actual result must be at most 2000" in resp.get_data(as_text=True)
    with app.app_context():
        assert db.session.query(TestRun).count() == 0


def test_fr13_run_without_steps_uses_chosen_result(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project())
    assert "choose the result yourself" in client.get(f"/tests/{test_id}/run").get_data(as_text=True)
    assert _run(client, test_id, {"result": "Maybe"}).status_code == 400
    assert _run(client, test_id, {"result": "Blocked"}).status_code == 302
    with app.app_context():
        assert db.session.get(TestCase, test_id).status == "Blocked"


# ---------- FR-20: execution history ----------

def test_fr20_history_lists_every_run_newest_first(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project())
    _run(client, test_id, {"result": "Failed", "notes": "first-try"})
    _run(client, test_id, {"result": "Passed", "notes": "second-try"})
    page = client.get(f"/tests/{test_id}").get_data(as_text=True)
    assert page.index("second-try") < page.index("first-try")
    with app.app_context():
        test = db.session.get(TestCase, test_id)
        assert test.status == "Passed"   # the latest run decides
        assert len(test.runs) == 2
    listing = client.get(f"/projects/{test.project_id}/tests?status=Passed").get_data(as_text=True)
    assert f"TC-{test_id}" in listing
    assert "No test cases with this status" in client.get(
        f"/projects/{test.project_id}/tests?status=Failed").get_data(as_text=True)


def test_fr20_run_keeps_old_step_text_after_edit(client, app, make_project, make_test_case):
    test_id = make_test_case(make_project(), steps=["Old wording"])
    (step_id,) = _step_ids(app, test_id)
    resp = _run(client, test_id, {f"step_{step_id}_result": "Passed"})
    client.post(f"/steps/{step_id}/edit", data={"action": "New wording"})
    assert "Old wording" in client.get(resp.headers["Location"]).get_data(as_text=True)


# ---------- FR-19: requirement status ----------

class _T:
    def __init__(self, status):
        self.status = status


def test_fr19_requirement_status_rules():
    assert requirement_status([]) == "Not Covered"
    assert requirement_status([_T("Not Run")]) == "Not Run"
    assert requirement_status([_T("Passed"), _T("Not Run")]) == "In Progress"
    assert requirement_status([_T("Passed"), _T("Passed")]) == "Passed"
    assert requirement_status([_T("Passed"), _T("Blocked")]) == "Blocked"
    assert requirement_status([_T("Blocked"), _T("Failed")]) == "Failed"


def test_fr19_requirement_status_follows_its_tests(client, app, make_project, make_epic,
                                                   make_requirement, make_test_case):
    project_id = make_project()
    req_id = make_requirement(make_epic(project_id))
    first, second = make_test_case(project_id, "T1"), make_test_case(project_id, "T2")

    def status():
        with app.app_context():
            return db.session.get(Requirement, req_id).test_status

    assert status() == "Not Covered"
    for test_id in (first, second):
        client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    assert status() == "Not Run"
    _run(client, first, {"result": "Passed"})
    assert status() == "In Progress"
    _run(client, second, {"result": "Failed"})
    assert status() == "Failed"
    assert "status-failed" in client.get(f"/requirements/{req_id}").get_data(as_text=True)
    _run(client, second, {"result": "Passed"})
    assert status() == "Passed"


# ---------- archived projects are read-only ----------

def test_archived_project_blocks_test_changes(client, app, make_project, make_epic,
                                              make_requirement, make_test_case):
    project_id = make_project()
    req_id = make_requirement(make_epic(project_id))
    test_id = make_test_case(project_id, steps=["A"])
    (step_id,) = _step_ids(app, test_id)
    client.post(f"/projects/{project_id}/archive")

    blocked = [
        (f"/projects/{project_id}/tests/new", {"title": "x"}),
        (f"/tests/{test_id}/edit", {"title": "x"}),
        (f"/tests/{test_id}/delete", {}),
        (f"/tests/{test_id}/links", {"requirement_id": req_id}),
        (f"/tests/{test_id}/links/{req_id}/delete", {}),
        (f"/tests/{test_id}/steps", {"action": "x"}),
        (f"/steps/{step_id}/edit", {"action": "x"}),
        (f"/steps/{step_id}/delete", {}),
        (f"/steps/{step_id}/move", {"direction": "up"}),
        (f"/tests/{test_id}/copy", {}),
        (f"/tests/{test_id}/run", {"result": "Passed"}),
    ]
    for url, data in blocked:
        assert client.post(url, data=data).status_code == 409, url
    # reading still works
    assert client.get(f"/tests/{test_id}").status_code == 200
    assert client.get(f"/projects/{project_id}/tests").status_code == 200


def test_unknown_items_are_404(client):
    for url in ("/tests/999", "/runs/999", "/steps/999/edit", "/projects/999/tests"):
        assert client.get(url).status_code == 404


def test_test_case_without_project_is_404(client, app):
    with app.app_context():
        orphan = TestCase(title="Made before FR-09")
        db.session.add(orphan)
        db.session.commit()
        orphan_id = orphan.id
    assert client.get(f"/tests/{orphan_id}").status_code == 404


# ---------- schema upgrade for databases created before FR-09 ----------

def test_add_missing_columns_upgrades_old_test_case_table():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE project (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE test_case (id INTEGER PRIMARY KEY, title VARCHAR(200))"))
        conn.execute(text("INSERT INTO test_case (title) VALUES ('old row')"))
    add_missing_columns(engine)
    add_missing_columns(engine)  # running it again changes nothing
    columns = {c["name"] for c in inspect(engine).get_columns("test_case")}
    assert {"project_id", "description", "preconditions", "created_at"} <= columns
    with engine.connect() as conn:
        assert conn.execute(text("SELECT title FROM test_case")).scalar() == "old row"


def test_add_missing_columns_skips_missing_tables():
    engine = create_engine("sqlite://")
    add_missing_columns(engine)
    assert not inspect(engine).has_table("test_case")
