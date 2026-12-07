"""FR-01..03: create, edit, archive projects."""


def test_fr01_create_project(client, make_project):
    project_id = make_project("Library App")
    page = client.get(f"/projects/{project_id}").get_data(as_text=True)
    assert "Library App" in page
    assert "Library App" in client.get("/projects").get_data(as_text=True)


def test_fr01_name_is_required(client):
    resp = client.post("/projects/new", data={"name": "   "})
    assert resp.status_code == 400
    assert "Name is required" in resp.get_data(as_text=True)


def test_fr01_name_too_long(client):
    resp = client.post("/projects/new", data={"name": "x" * 121})
    assert resp.status_code == 400


def test_new_project_form_shows(client):
    assert client.get("/projects/new").status_code == 200
    assert "No projects yet" in client.get("/projects").get_data(as_text=True)


def test_fr02_edit_project(client, make_project):
    project_id = make_project("Old name")
    assert client.get(f"/projects/{project_id}/edit").status_code == 200
    resp = client.post(f"/projects/{project_id}/edit", data={"name": "New name"})
    assert resp.status_code == 302
    assert "New name" in client.get(f"/projects/{project_id}").get_data(as_text=True)


def test_fr02_edit_rejects_empty_name(client, make_project):
    project_id = make_project()
    assert client.post(f"/projects/{project_id}/edit", data={"name": ""}).status_code == 400


def test_fr03_archive_hides_project_and_restore_brings_it_back(client, make_project):
    project_id = make_project("Hidden One")
    client.post(f"/projects/{project_id}/archive")
    assert "Hidden One" not in client.get("/projects").get_data(as_text=True)
    assert "Hidden One" in client.get("/projects?archived=1").get_data(as_text=True)
    # still there, never deleted
    assert client.get(f"/projects/{project_id}").status_code == 200
    client.post(f"/projects/{project_id}/restore")
    assert "Hidden One" in client.get("/projects").get_data(as_text=True)


def test_fr03_archived_project_is_read_only(client, make_project):
    project_id = make_project()
    client.post(f"/projects/{project_id}/archive")
    assert client.post(f"/projects/{project_id}/edit", data={"name": "x"}).status_code == 409
    assert client.post(f"/projects/{project_id}/epics", data={"title": "x"}).status_code == 409


def test_unknown_project_is_404(client):
    assert client.get("/projects/999").status_code == 404
