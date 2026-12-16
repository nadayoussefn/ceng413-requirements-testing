"""Member 1 (bonus, slide 7): evidence attachments. Storage is faked; nothing real is sent."""
import io
import urllib.error

import pytest

from devtrack import evidence, storage
from devtrack.db import db
from devtrack.models import Attachment, TestRun

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
PDF = b"%PDF-1.7 fake"


@pytest.fixture
def fake_storage(monkeypatch):
    files = {}
    monkeypatch.setattr(storage, "configured", lambda: True)
    monkeypatch.setattr(storage, "put_object", lambda key, data, ct: files.__setitem__(key, data))
    monkeypatch.setattr(storage, "get_object", lambda key: files.get(key))
    return files


@pytest.fixture
def run_id(app, client, make_project, make_test_case):
    test_id = make_test_case(make_project())
    resp = client.post(f"/tests/{test_id}/run", data={"result": "Failed"})
    return int(resp.headers["Location"].rstrip("/").split("/")[-1])


def _upload(client, run_id, data, name="screen.png"):
    return client.post(f"/runs/{run_id}/evidence", data={"file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data", follow_redirects=True)


def _attachment(app):
    with app.app_context():
        return db.session.query(Attachment).one()


# ---------- upload and download ----------

def test_upload_a_screenshot_and_view_it(app, client, fake_storage, run_id):
    page = client.get(f"/runs/{run_id}").get_data(as_text=True)
    assert "No evidence attached yet." in page and "Upload evidence" in page

    resp = _upload(client, run_id, PNG, "login error.png")
    page = resp.get_data(as_text=True)
    assert "login_error.png attached as evidence." in page     # name is cleaned
    assert "evidence-thumb" in page and "tester" in page

    a = _attachment(app)
    assert a.content_type == "image/png" and a.size == len(PNG)
    assert a.object_key.startswith(f"runs/{run_id}/") and a.object_key.endswith(".png")
    assert fake_storage[a.object_key] == PNG                   # the bytes are in storage
    with app.app_context():
        assert db.session.get(TestRun, run_id).attachments[0].id == a.id

    file = client.get(f"/evidence/{a.id}")
    assert file.status_code == 200 and file.data == PNG
    assert file.headers["Content-Type"] == "image/png"
    assert file.headers["Content-Disposition"].startswith("inline;")
    assert file.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in file.headers["Content-Security-Policy"]


def test_pdf_and_text_files_download_instead_of_opening(app, client, fake_storage, run_id):
    _upload(client, run_id, PDF, "report.pdf")
    _upload(client, run_id, b"step 2 failed: 500\n", "server.log")
    with app.app_context():
        pdf, log = db.session.query(Attachment).order_by(Attachment.id).all()
        assert log.content_type == "text/plain; charset=utf-8"
    assert client.get(f"/evidence/{pdf.id}").headers["Content-Disposition"].startswith("attachment;")
    assert client.get(f"/evidence/{log.id}").headers["Content-Type"] == "text/plain; charset=utf-8"


@pytest.mark.parametrize(("data", "name", "message"), [
    (b"MZ\x90\x00", "virus.exe", "Only PNG, JPEG"),
    (b"MZ\x90\x00", "no-extension", "Only PNG, JPEG"),
    (b"<script>alert(1)</script>", "fake.png", "not really a PNG"),
    (b"\xff\xfe\x00bad", "notes.txt", "not really a TXT"),
    (b"has\x00nul", "notes.txt", "not really a TXT"),
    (b"", "empty.png", "The file is empty."),
    (b"\x89PNG\r\n\x1a\n" + b"0" * evidence.MAX_BYTES, "huge.png", "larger than 5 MB"),
])
def test_files_that_break_the_rules_are_refused(app, client, fake_storage, run_id, data, name,
                                                message):
    page = _upload(client, run_id, data, name).get_data(as_text=True)
    assert message in page
    with app.app_context():
        assert db.session.query(Attachment).count() == 0
    assert fake_storage == {}


def test_every_allowed_type_is_accepted(app, client, fake_storage, run_id):
    samples = {"a.jpg": b"\xff\xd8\xff\xe0x", "b.jpeg": b"\xff\xd8\xff\xe1x", "c.gif": b"GIF89a..",
               "d.webp": b"RIFF\x00\x00\x00\x00WEBPVP8 ", "e.PNG": PNG}
    for name, data in samples.items():
        assert "attached as evidence" in _upload(client, run_id, data, name).get_data(as_text=True)
    with app.app_context():
        assert db.session.query(Attachment).count() == 5


def test_requests_over_6_mb_are_refused(client, fake_storage, run_id):
    resp = client.post(f"/runs/{run_id}/evidence",
                       data={"file": (io.BytesIO(b"0" * (6 * 1024 * 1024 + 10)), "big.png")},
                       content_type="multipart/form-data")
    assert resp.status_code == 413


def test_no_file_chosen(client, fake_storage, run_id):
    resp = client.post(f"/runs/{run_id}/evidence", data={}, follow_redirects=True)
    assert "Choose a file first." in resp.get_data(as_text=True)


# ---------- storage missing or failing ----------

def test_without_storage_the_page_says_so(client, run_id, monkeypatch):
    monkeypatch.setattr(storage, "configured", lambda: False)
    page = client.get(f"/runs/{run_id}").get_data(as_text=True)
    assert "File storage is not set up" in page and "Upload evidence" not in page
    resp = _upload(client, run_id, PNG)
    assert "File storage is not set up" in resp.get_data(as_text=True)


def test_storage_errors_are_shown_not_crashed(app, client, fake_storage, run_id, monkeypatch):
    def broken(*args):
        raise storage.StorageError("down")

    monkeypatch.setattr(storage, "put_object", broken)
    assert "could not be saved" in _upload(client, run_id, PNG).get_data(as_text=True)

    monkeypatch.setattr(storage, "put_object", lambda key, data, ct: None)
    _upload(client, run_id, PNG)
    a = _attachment(app)
    monkeypatch.setattr(storage, "get_object", broken)
    assert client.get(f"/evidence/{a.id}").status_code == 503
    monkeypatch.setattr(storage, "get_object", lambda key: None)
    assert client.get(f"/evidence/{a.id}").status_code == 404
    monkeypatch.setattr(storage, "configured", lambda: False)
    assert client.get(f"/evidence/{a.id}").status_code == 404


# ---------- who may upload and see ----------

def test_roles_for_evidence(app, client, user_client, fake_storage, make_project, make_test_case):
    project_id = make_project()
    test_id = make_test_case(project_id)
    run = int(client.post(f"/tests/{test_id}/run", data={"result": "Failed"})
              .headers["Location"].split("/")[-1])
    qa, ba, outsider = user_client("quinn"), user_client("bella"), user_client("outsider")
    client.post(f"/projects/{project_id}/members", data={"username": "quinn", "role": "QA"})
    client.post(f"/projects/{project_id}/members", data={"username": "bella", "role": "BA"})

    assert "attached as evidence" in _upload(qa, run, PNG).get_data(as_text=True)
    a = _attachment(app)
    assert ba.get(f"/evidence/{a.id}").status_code == 200        # every member may look
    assert "Upload evidence" not in ba.get(f"/runs/{run}").get_data(as_text=True)
    assert _upload(ba, run, PNG).status_code == 403              # only PM and QA upload
    assert outsider.get(f"/evidence/{a.id}").status_code == 404
    assert outsider.get("/evidence/999").status_code == 404


def test_archived_project_takes_no_new_evidence(client, fake_storage, run_id, make_project):
    with client.application.app_context():
        project_id = db.session.get(TestRun, run_id).test_case.project_id
    client.post(f"/projects/{project_id}/archive")
    assert client.post(f"/runs/{run_id}/evidence",
                       data={"file": (io.BytesIO(PNG), "a.png")}).status_code == 409


# ---------- the small S3 client ----------

@pytest.fixture
def rustfs_env(monkeypatch):
    for key, value in {"ENDPOINT": "rustfs", "PORT": "9000", "USE_SSL": "false",
                       "ACCESS_KEY": "AKIDTEST", "SECRET_KEY": "secret-test",
                       "BUCKET": "evidence"}.items():
        monkeypatch.setenv(f"RUSTFS_{key}", value)
    monkeypatch.setattr(storage, "_bucket_ready", False)


def test_configured_needs_every_key(rustfs_env, monkeypatch):
    assert storage.configured() is True
    monkeypatch.delenv("RUSTFS_SECRET_KEY")
    assert storage.configured() is False


def test_signed_request_shape(rustfs_env, monkeypatch):
    from datetime import UTC, datetime
    req = storage.signed_request("PUT", "/evidence/runs/1/a.png", b"data", "image/png",
                                 now=datetime(2026, 12, 16, 12, 0, tzinfo=UTC))
    assert req.full_url == "http://rustfs:9000/evidence/runs/1/a.png"
    assert req.get_method() == "PUT" and req.data == b"data"
    auth = req.get_header("Authorization")
    assert auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDTEST/20261216/us-east-1/s3/aws4_request, ")
    assert "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, Signature=" in auth
    assert req.get_header("X-amz-date") == "20261216T120000Z"
    assert "secret-test" not in auth                             # the secret is never sent
    get = storage.signed_request("GET", "/evidence/k")
    assert get.data is None and "content-type" not in get.get_header("Authorization")
    monkeypatch.setenv("RUSTFS_USE_SSL", "true")
    monkeypatch.setenv("RUSTFS_PORT", "443")
    assert storage.signed_request("GET", "/b").full_url == "https://rustfs/b"


class _Resp:
    def __init__(self, status, body=b""):
        self.status, self.body = status, body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


def _fake_urlopen(monkeypatch, answers):
    """answers: list of (method, status, body); HTTP errors are raised like urllib does."""
    calls = []

    def fake(request, timeout):
        method, status, body = answers.pop(0)
        assert request.get_method() == method
        calls.append(request.full_url)
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "err", {}, io.BytesIO(body))
        return _Resp(status, body)

    monkeypatch.setattr(storage.urllib.request, "urlopen", fake)
    return calls


def test_bucket_is_created_once_and_files_round_trip(rustfs_env, monkeypatch):
    calls = _fake_urlopen(monkeypatch, [("HEAD", 404, b""), ("PUT", 200, b""), ("PUT", 200, b""),
                                        ("PUT", 200, b""), ("GET", 200, b"bytes"),
                                        ("GET", 404, b"")])
    storage.put_object("runs/1/a.png", b"bytes", "image/png")
    storage.put_object("runs/1/b.png", b"bytes", "image/png")   # bucket is not checked again
    assert storage.get_object("runs/1/a.png") == b"bytes"
    assert storage.get_object("runs/1/missing.png") is None
    assert calls[:2] == ["http://rustfs:9000/evidence", "http://rustfs:9000/evidence"]


def test_existing_bucket_and_storage_errors(rustfs_env, monkeypatch):
    _fake_urlopen(monkeypatch, [("HEAD", 200, b""), ("PUT", 500, b"")])
    with pytest.raises(storage.StorageError, match="Upload failed"):
        storage.put_object("k", b"x", "image/png")
    monkeypatch.setattr(storage, "_bucket_ready", False)
    _fake_urlopen(monkeypatch, [("HEAD", 404, b""), ("PUT", 403, b"")])
    with pytest.raises(storage.StorageError, match="create the bucket"):
        storage.ensure_bucket()
    _fake_urlopen(monkeypatch, [("HEAD", 403, b"")])
    with pytest.raises(storage.StorageError, match="check the bucket"):
        storage.ensure_bucket()
    _fake_urlopen(monkeypatch, [("HEAD", 404, b""), ("PUT", 409, b"")])
    storage.ensure_bucket()                                      # created by another copy: fine
    _fake_urlopen(monkeypatch, [("GET", 500, b"")])
    with pytest.raises(storage.StorageError, match="Download failed"):
        storage.get_object("k")


def test_network_errors_become_storage_errors(rustfs_env, monkeypatch):
    def down(request, timeout):
        raise OSError("connection refused")

    monkeypatch.setattr(storage.urllib.request, "urlopen", down)
    with pytest.raises(storage.StorageError, match="not reachable"):
        storage.get_object("k")
