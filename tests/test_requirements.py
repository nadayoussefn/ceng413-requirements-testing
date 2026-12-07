"""FR-05..08: requirements, filters and linked tests."""
from devtrack.db import db
from devtrack.models import Requirement, TestCase


def test_fr05_create_requirement_with_acceptance_criteria(client, make_project, make_epic,
                                                          make_requirement):
    epic_id = make_epic(make_project())
    assert client.get(f"/epics/{epic_id}/requirements/new").status_code == 200
    req_id = make_requirement(epic_id, "Borrow max 3", "Fourth borrow is refused\nMessage shown")
    page = client.get(f"/requirements/{req_id}").get_data(as_text=True)
    assert f"REQ-{req_id}" in page
    assert "<li>Fourth borrow is refused</li>" in page
    assert "<li>Message shown</li>" in page


def test_fr05_acceptance_criteria_required(client, make_project, make_epic):
    epic_id = make_epic(make_project())
    resp = client.post(f"/epics/{epic_id}/requirements/new", data={"title": "X"})
    assert resp.status_code == 400
    assert "Acceptance criteria is required" in resp.get_data(as_text=True)


def test_fr06_edit_requirement(client, make_project, make_epic, make_requirement):
    req_id = make_requirement(make_epic(make_project()))
    assert client.get(f"/requirements/{req_id}/edit").status_code == 200
    resp = client.post(f"/requirements/{req_id}/edit",
                       data={"title": "Updated title", "acceptance_criteria": "New rule"})
    assert resp.status_code == 302
    assert "Updated title" in client.get(f"/requirements/{req_id}").get_data(as_text=True)


def test_fr06_edit_requirement_validates(client, make_project, make_epic, make_requirement):
    req_id = make_requirement(make_epic(make_project()))
    resp = client.post(f"/requirements/{req_id}/edit", data={"title": "", "acceptance_criteria": "x"})
    assert resp.status_code == 400


def test_fr07_filter_by_epic_priority_and_search(client, make_project, make_epic,
                                                 make_requirement):
    project_id = make_project()
    high = make_epic(project_id, "Borrowing", "High")
    low = make_epic(project_id, "Reports", "Low")
    make_requirement(high, "Borrow max 3 books")
    make_requirement(low, "Monthly report")

    def titles(query):
        return client.get(f"/projects/{project_id}/requirements{query}").get_data(as_text=True)

    everything = titles("")
    assert "Borrow max 3 books" in everything and "Monthly report" in everything

    by_epic = titles(f"?epic={low}")
    assert "Monthly report" in by_epic and "Borrow max 3 books" not in by_epic

    by_priority = titles("?priority=High")
    assert "Borrow max 3 books" in by_priority and "Monthly report" not in by_priority

    by_search = titles("?q=monthly")
    assert "Monthly report" in by_search and "Borrow max 3 books" not in by_search

    assert "No requirements match" in titles("?q=nothing-like-this")


def test_fr07_filter_only_shows_this_project(client, make_project, make_epic, make_requirement):
    first, second = make_project("A"), make_project("B")
    make_requirement(make_epic(second), "Belongs to B")
    assert "Belongs to B" not in client.get(f"/projects/{first}/requirements").get_data(as_text=True)


def test_fr08_shows_linked_tests(client, app, make_project, make_epic, make_requirement):
    req_id = make_requirement(make_epic(make_project()))
    page = client.get(f"/requirements/{req_id}").get_data(as_text=True)
    assert "No tests are linked" in page

    with app.app_context():
        requirement = db.session.get(Requirement, req_id)
        requirement.test_cases.append(TestCase(title="Try a fourth borrow"))
        db.session.commit()

    page = client.get(f"/requirements/{req_id}").get_data(as_text=True)
    assert "Try a fourth borrow" in page


def test_archived_project_blocks_requirement_changes(client, make_project, make_epic,
                                                     make_requirement):
    project_id = make_project()
    epic_id = make_epic(project_id)
    req_id = make_requirement(epic_id)
    client.post(f"/projects/{project_id}/archive")
    assert client.post(f"/epics/{epic_id}/requirements/new",
                       data={"title": "x", "acceptance_criteria": "y"}).status_code == 409
    assert client.post(f"/requirements/{req_id}/edit",
                       data={"title": "x", "acceptance_criteria": "y"}).status_code == 409
    assert client.post(f"/epics/{epic_id}/edit", data={"title": "x"}).status_code == 409
