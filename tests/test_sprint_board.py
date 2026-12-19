"""Member 3: FR-21 sprint progress and FR-22 sprint board (one column per test status)."""
from devtrack.db import db
from devtrack.models import Sprint
from devtrack.sprints import BOARD_COLUMNS, sprint_board


def _sprint(client, app, project_id):
    client.post(f"/projects/{project_id}/sprints/new",
                data={"name": "Sprint 1", "start_date": "2026-12-01", "end_date": "2026-12-14"})
    with app.app_context():
        return db.session.query(Sprint).one().id


def _column(page, status):
    """The HTML of one board column."""
    start = page.index(f'aria-label="{status}"')
    end = page.find("</section>", start)
    return page[start:end]


def test_empty_sprint_shows_empty_board(client, app, make_project):
    sprint_id = _sprint(client, app, make_project())
    page = client.get(f"/sprints/{sprint_id}").get_data(as_text=True)
    assert "<strong>0 of 0</strong> requirements verified (0%)" in page
    for status in BOARD_COLUMNS:
        assert f'aria-label="{status}"' in page
    with app.app_context():
        board = sprint_board(db.session.get(Sprint, sprint_id))
        assert board["total"] == 0 and board["percent"] == 0


def test_progress_and_board_columns(client, app, make_project, make_epic, make_requirement,
                                    make_test_case):
    project_id = make_project()
    epic_id = make_epic(project_id)
    reqs = {name: make_requirement(epic_id, name) for name in
            ("Covered not", "Never run", "Half done", "All good", "Broken", "Stuck")}
    sprint_id = _sprint(client, app, project_id)

    def test_for(req, result=None):
        test_id = make_test_case(project_id, f"test {req}")
        client.post(f"/tests/{test_id}/links", data={"requirement_id": reqs[req]})
        if result:
            client.post(f"/tests/{test_id}/run", data={"result": result})
        return test_id

    test_for("Never run")
    test_for("Half done", "Passed")
    test_for("Half done")
    test_for("All good", "Passed")
    broken = test_for("Broken", "Failed")
    test_for("Stuck", "Blocked")
    for req_id in reqs.values():
        client.post(f"/sprints/{sprint_id}/requirements/{req_id}/assign")

    page = client.get(f"/sprints/{sprint_id}").get_data(as_text=True)
    assert "<strong>1 of 6</strong> requirements verified (17%)" in page
    expected = {"Not Covered": "Covered not", "Not Run": "Never run", "In Progress": "Half done",
                "Passed": "All good", "Failed": "Broken", "Blocked": "Stuck"}
    for status, title in expected.items():
        column = _column(page, status)
        assert title in column, status
        assert sum(t in column for t in expected.values()) == 1, status

    # FR-23: the board changes as soon as QA saves a new result
    client.post(f"/tests/{broken}/run", data={"result": "Passed"})
    page = client.get(f"/sprints/{sprint_id}").get_data(as_text=True)
    assert "Broken" in _column(page, "Passed") and "Broken" not in _column(page, "Failed")
    assert "<strong>2 of 6</strong> requirements verified (33%)" in page
