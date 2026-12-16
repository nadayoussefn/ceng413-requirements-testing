"""Member 1: project dashboard (coverage %, test pass rate, pass rate per sprint, failed tests)."""
from devtrack.dashboard import percent
from devtrack.db import db
from devtrack.models import Sprint


def _page(client, project_id):
    resp = client.get(f"/projects/{project_id}/dashboard")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _make_sprint(client, app, project_id, name):
    resp = client.post(f"/projects/{project_id}/sprints/new",
                       data={"name": name, "start_date": "2026-12-01", "end_date": "2026-12-14"})
    assert resp.status_code == 302
    with app.app_context():
        return db.session.query(Sprint).filter_by(name=name).one().id


def test_percent_rounds_and_handles_zero():
    assert percent(0, 0) == 0
    assert percent(1, 3) == 33
    assert percent(2, 3) == 67
    assert percent(4, 4) == 100


def test_dashboard_of_empty_project(client, make_project):
    page = _page(client, make_project())
    assert 'id="coverage">0%' in page
    assert 'id="test-pass-rate">0%' in page
    assert 'id="failed-count">0' in page
    assert "No requirements yet." in page
    assert "No sprints yet." in page
    assert "No failed tests." in page


def test_project_page_links_to_dashboard(client, make_project):
    project_id = make_project()
    page = client.get(f"/projects/{project_id}").get_data(as_text=True)
    assert f"/projects/{project_id}/dashboard" in page


def test_unknown_project_dashboard_is_404(client):
    assert client.get("/projects/999/dashboard").status_code == 404


def test_dashboard_numbers(client, app, make_project, make_epic, make_requirement,
                           make_test_case):
    project_id = make_project()
    epic_id = make_epic(project_id)
    passing_req = make_requirement(epic_id, "Borrow max 3 books")
    failing_req = make_requirement(epic_id, "Return a book")
    make_requirement(epic_id, "Search books")  # no test: not covered

    passing = make_test_case(project_id, "Fourth borrow is refused")
    failing = make_test_case(project_id, "Return updates stock")
    make_test_case(project_id, "Never run")  # not linked, not run
    client.post(f"/tests/{passing}/links", data={"requirement_id": passing_req})
    client.post(f"/tests/{failing}/links", data={"requirement_id": failing_req})
    client.post(f"/tests/{passing}/run", data={"result": "Passed"})
    client.post(f"/tests/{failing}/run", data={"result": "Failed"})

    sprint = _make_sprint(client, app, project_id, "Sprint 1")
    _make_sprint(client, app, project_id, "Sprint 2")  # empty sprint
    for req in (passing_req, failing_req):
        client.post(f"/sprints/{sprint}/requirements/{req}/assign")

    page = _page(client, project_id)
    assert 'id="coverage">67%' in page              # 2 of 3 requirements have a test
    assert "2 of 3 have a test" in page
    assert 'id="test-pass-rate">50%' in page        # 1 passed of 2 tests that ran
    assert "2 of 3 tests run" in page
    assert 'id="failed-count">1' in page
    assert f"TC-{failing}" in page and "Return updates stock" in page
    assert "Fourth borrow is refused" not in page   # passing tests are not listed
    assert "1 of 2" in page and "Sprint 1 pass rate 50%" in page
    assert "No requirements" in page                 # Sprint 2 has none
    assert 'title="Passed: 1"' in page and 'title="Failed: 1"' in page
    assert 'title="Not Covered: 1"' in page


def test_dashboard_works_for_archived_project(client, make_project):
    project_id = make_project()
    client.post(f"/projects/{project_id}/archive")
    assert 'id="coverage">0%' in _page(client, project_id)
