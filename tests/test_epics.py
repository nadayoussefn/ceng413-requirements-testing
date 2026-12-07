"""FR-04: epics with priority."""


def test_fr04_add_epic_with_priority(client, make_project, make_epic):
    project_id = make_project()
    make_epic(project_id, "Borrowing", "High")
    page = client.get(f"/projects/{project_id}").get_data(as_text=True)
    assert "Borrowing" in page
    assert "prio-high" in page


def test_fr04_bad_priority_is_rejected(client, make_project):
    project_id = make_project()
    resp = client.post(f"/projects/{project_id}/epics", data={"title": "X", "priority": "Urgent"})
    assert resp.status_code == 400
    assert "Priority must be" in resp.get_data(as_text=True)


def test_fr04_edit_epic(client, make_project, make_epic):
    project_id = make_project()
    epic_id = make_epic(project_id, "Old", "Low")
    assert client.get(f"/epics/{epic_id}/edit").status_code == 200
    resp = client.post(f"/epics/{epic_id}/edit", data={"title": "New", "priority": "Medium"})
    assert resp.status_code == 302
    page = client.get(f"/projects/{project_id}").get_data(as_text=True)
    assert "New" in page and "prio-medium" in page


def test_fr04_edit_epic_requires_title(client, make_project, make_epic):
    epic_id = make_epic(make_project())
    assert client.post(f"/epics/{epic_id}/edit", data={"title": "", "priority": "Low"}).status_code == 400
