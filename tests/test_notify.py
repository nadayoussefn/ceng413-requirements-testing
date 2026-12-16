"""Member 1: failed test run -> n8n webhook (Google Sheet row + team email). Nothing is really sent."""
import json
import urllib.request

import pytest

from devtrack import notify
from devtrack.db import db
from devtrack.models import Sprint

URL = "https://n8n.example.test/webhook/devtrack-test-failed"


@pytest.fixture
def sent(monkeypatch):
    """Capture what would be sent, and run it right away instead of in a thread."""
    calls = []
    monkeypatch.setattr(notify, "_post", lambda url, token, payload: calls.append((url, token, payload)))

    class NowThread:
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)

    monkeypatch.setattr(notify.threading, "Thread", NowThread)
    return calls


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_URL", URL)
    monkeypatch.setenv("N8N_WEBHOOK_TOKEN", "test-token")
    monkeypatch.delenv("APP_URL", raising=False)


def _failing_test(client, app, make_project, make_epic, make_requirement, make_test_case):
    project_id = make_project("Library App")
    req_id = make_requirement(make_epic(project_id), "Borrow max 3 books")
    test_id = make_test_case(project_id, "Fourth borrow is refused", steps=["Log in", "Borrow a fourth"])
    client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    client.post(f"/projects/{project_id}/sprints/new",
                data={"name": "Sprint 1", "start_date": "2026-12-01", "end_date": "2026-12-14"})
    with app.app_context():
        sprint_id = db.session.query(Sprint).one().id
    client.post(f"/sprints/{sprint_id}/requirements/{req_id}/assign")
    return test_id


def _step_ids(app, test_id):
    from devtrack.models import TestCase
    with app.app_context():
        return [s.id for s in db.session.get(TestCase, test_id).steps]


def test_failed_run_is_sent_to_n8n(client, app, configured, sent, make_project, make_epic,
                                   make_requirement, make_test_case):
    test_id = _failing_test(client, app, make_project, make_epic, make_requirement, make_test_case)
    first, second = _step_ids(app, test_id)
    resp = client.post(f"/tests/{test_id}/run", data={
        f"step_{first}_result": "Passed", f"step_{second}_result": "Failed",
        "executed_by": "Member 2", "notes": "fourth borrow was allowed"})
    assert resp.status_code == 302

    assert len(sent) == 1
    url, token, payload = sent[0]
    assert url == URL and token == "test-token"
    assert payload["event"] == "test_failed"
    assert payload["project"] == "Library App"
    assert payload["test_code"] == f"TC-{test_id}"
    assert payload["test_title"] == "Fourth borrow is refused"
    assert payload["requirements"].endswith("Borrow max 3 books")
    assert payload["sprints"] == "Sprint 1"
    assert payload["failed_steps"] == "2"
    assert payload["executed_by"] == "Member 2"
    assert payload["notes"] == "fourth borrow was allowed"
    assert payload["link"].startswith("http://localhost/runs/")
    json.dumps(payload)  # it must be plain JSON


def test_passed_and_blocked_runs_are_not_sent(client, app, configured, sent, make_project,
                                              make_test_case):
    test_id = make_test_case(make_project())
    client.post(f"/tests/{test_id}/run", data={"result": "Passed"})
    client.post(f"/tests/{test_id}/run", data={"result": "Blocked"})
    assert sent == []


def test_nothing_is_sent_without_a_webhook(client, app, sent, monkeypatch, make_project,
                                           make_test_case):
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)
    test_id = make_test_case(make_project())
    assert client.post(f"/tests/{test_id}/run", data={"result": "Failed"}).status_code == 302
    assert sent == []


def test_only_https_webhooks_are_used(monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_URL", "http://n8n.example.test/webhook/x")
    assert notify.webhook_url() == ""
    monkeypatch.setenv("N8N_WEBHOOK_URL", f"  {URL}  ")
    assert notify.webhook_url() == URL


def test_app_url_is_used_for_the_link(client, app, configured, sent, monkeypatch, make_project,
                                      make_test_case):
    monkeypatch.setenv("APP_URL", "https://devtrack.example.test/")
    test_id = make_test_case(make_project())
    client.post(f"/tests/{test_id}/run", data={"result": "Failed"})
    assert sent[0][2]["link"].startswith("https://devtrack.example.test/runs/")
    assert sent[0][2]["failed_steps"] == ""  # a test without steps has no failed step numbers


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b"ok"


def test_post_sends_json_with_the_token(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["request"], seen["timeout"] = request, timeout
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    notify._post(URL, "secret-token", {"event": "test_failed"})
    request = seen["request"]
    assert request.full_url == URL and request.get_method() == "POST"
    assert request.get_header("X-devtrack-token") == "secret-token"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {"event": "test_failed"}
    assert seen["timeout"] == notify.TIMEOUT_SECONDS


def test_post_never_raises_when_n8n_is_down(monkeypatch, caplog):
    def broken(request, timeout):
        raise OSError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    notify._post(URL, "t", {"event": "test_failed"})  # must not raise
    assert "n8n webhook failed" in caplog.text


def test_background_thread_is_started(client, app, configured, monkeypatch, make_project,
                                      make_test_case):
    started = []

    class FakeThread:
        def __init__(self, target, args, daemon):
            assert daemon is True
            started.append(args)

        def start(self):
            pass

    monkeypatch.setattr(notify.threading, "Thread", FakeThread)
    test_id = make_test_case(make_project())
    client.post(f"/tests/{test_id}/run", data={"result": "Failed"})
    assert len(started) == 1 and started[0][0] == URL
