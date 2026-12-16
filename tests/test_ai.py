"""Member 1 (bonus 3, slide 7): AI helpers. No real AI request is ever sent in these tests."""
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from devtrack import ai
from devtrack.db import db
from devtrack.models import Epic, Sprint, SprintSummary, TestCase


@pytest.fixture
def answers(monkeypatch):
    """Turn AI on with a fake key and answer from a list; records every prompt."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = {"answers": [], "prompts": []}

    def fake_ask(prompt, schema):
        state["prompts"].append(prompt)
        answer = state["answers"].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ai, "ask", fake_ask)
    return state


@pytest.fixture
def setup(app, client, make_project, make_epic, make_requirement, make_test_case):
    project_id = make_project("Library App")
    epic_id = make_epic(project_id, "Borrowing", "Low")
    req_id = make_requirement(epic_id, "Borrow max 3 books", "Fourth borrow is refused")
    test_id = make_test_case(project_id, "Fourth borrow")
    client.post(f"/tests/{test_id}/links", data={"requirement_id": req_id})
    client.post(f"/tests/{test_id}/run", data={"result": "Failed"})
    client.post(f"/projects/{project_id}/sprints/new",
                data={"name": "Sprint 1", "start_date": "2026-12-01", "end_date": "2026-12-14"})
    with app.app_context():
        sprint_id = db.session.query(Sprint).one().id
    client.post(f"/sprints/{sprint_id}/requirements/{req_id}/assign")
    return {"project": project_id, "epic": epic_id, "req": req_id, "sprint": sprint_id}


def _text(resp):
    return resp.get_data(as_text=True)


# ---------- buttons ----------

def test_ai_buttons_only_show_with_a_key_and_the_right_role(client, user_client, setup,
                                                           monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert "(AI)" not in _text(client.get(f"/projects/{setup['project']}"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert "Suggest priority (AI)" in _text(client.get(f"/projects/{setup['project']}"))
    assert "Draft test cases (AI)" in _text(client.get(f"/requirements/{setup['req']}"))
    assert "Summarize sprint (AI)" in _text(client.get(f"/sprints/{setup['sprint']}"))

    qa = user_client("quinn")
    client.post(f"/projects/{setup['project']}/members", data={"username": "quinn", "role": "QA"})
    assert "Suggest priority (AI)" not in _text(qa.get(f"/projects/{setup['project']}"))
    assert "Draft test cases (AI)" in _text(qa.get(f"/requirements/{setup['req']}"))
    assert "Summarize sprint (AI)" not in _text(qa.get(f"/sprints/{setup['sprint']}"))


def test_helpers_are_off_without_a_key(client, setup, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for url in (f"/epics/{setup['epic']}/ai/priority", f"/requirements/{setup['req']}/ai/tests",
                f"/sprints/{setup['sprint']}/ai/summary"):
        assert "AI is not set up" in _text(client.post(url, follow_redirects=True)), url


# ---------- 1. priority ----------

def test_priority_suggestion_accept_and_reject(app, client, setup, answers):
    answers["answers"] = [{"priority": "High", "reason": "Borrowing is the core flow."}]
    page = _text(client.post(f"/epics/{setup['epic']}/ai/priority"))
    assert "The AI suggests" in page and "Borrowing is the core flow." in page
    assert "Accept: set to High" in page and "Reject" in page
    assert "Epic: Borrowing" in answers["prompts"][0] and "Borrow max 3 books" in answers["prompts"][0]
    with app.app_context():
        assert db.session.get(Epic, setup["epic"]).priority == "Low"   # nothing changed yet

    resp = client.post(f"/epics/{setup['epic']}/ai/priority/accept", data={"priority": "High"},
                       follow_redirects=True)
    assert "AI suggestion accepted" in _text(resp)
    with app.app_context():
        assert db.session.get(Epic, setup["epic"]).priority == "High"
    bad = client.post(f"/epics/{setup['epic']}/ai/priority/accept", data={"priority": "Urgent"})
    assert bad.status_code == 400


def test_priority_bad_answer_or_error(client, setup, answers):
    answers["answers"] = [{"priority": "Urgent", "reason": "x"},
                          ai.AIError("The AI is busy right now. Try again in a minute.")]
    url = f"/epics/{setup['epic']}/ai/priority"
    assert "did not give a usable priority" in _text(client.post(url, follow_redirects=True))
    assert "The AI is busy" in _text(client.post(url, follow_redirects=True))


# ---------- 2. test case drafts ----------

def test_draft_tests_only_ticked_ones_are_created(app, client, setup, answers):
    drafts = [{"title": "Fourth borrow is refused", "preconditions": "Member has 3 books",
               "steps": [{"action": "Borrow a fourth book", "expected_result": "Refused"},
                         {"action": "", "expected_result": "ignored"}]},
              {"title": "Third borrow works", "preconditions": "",
               "steps": [{"action": "Borrow a third book", "expected_result": "Allowed"}]},
              {"title": "", "preconditions": "", "steps": []},                  # no title: dropped
              {"title": "Extra 1", "preconditions": "", "steps": []},
              {"title": "Extra 2", "preconditions": "", "steps": []}]          # over the limit
    answers["answers"] = [{"tests": drafts}]
    page = _text(client.post(f"/requirements/{setup['req']}/ai/tests"))
    assert "Fourth borrow is refused" in page and "Third borrow works" in page
    assert "Extra 1" in page and "Extra 2" not in page                       # at most 3
    assert "Fourth borrow is refused" in answers["prompts"][0]              # criteria were sent

    chosen = json.dumps(ai.clean_draft(drafts[0]))
    resp = client.post(f"/requirements/{setup['req']}/ai/tests/accept",
                       data={"draft": [chosen, "not json", json.dumps({"title": ""})]},
                       follow_redirects=True)
    assert "1 test case(s) created" in _text(resp)
    with app.app_context():
        test = db.session.query(TestCase).filter_by(title="Fourth borrow is refused").one()
        assert [s.action for s in test.steps] == ["Borrow a fourth book"]
        assert [r.id for r in test.requirements] == [setup["req"]]
        assert "Drafted with AI" in test.description
    resp = client.post(f"/requirements/{setup['req']}/ai/tests/accept", data={},
                       follow_redirects=True)
    assert "No test cases were chosen" in _text(resp)


def test_drafts_are_cleaned_and_limited():
    assert ai.clean_draft("text") is None
    long = ai.clean_draft({"title": "t" * 500, "preconditions": None,
                           "steps": [{"action": "a", "expected_result": None}] * 20 + ["x"]})
    assert len(long["title"]) == 200 and long["preconditions"] == ""
    assert len(long["steps"]) == ai.MAX_STEPS and long["steps"][0]["expected_result"] == ""


def test_draft_tests_without_usable_answer_or_on_error(client, setup, answers):
    answers["answers"] = [{"tests": [{"title": " "}]}, ai.AIError("The AI declined this request.")]
    url = f"/requirements/{setup['req']}/ai/tests"
    assert "did not write any usable test cases" in _text(client.post(url, follow_redirects=True))
    assert "declined" in _text(client.post(url, follow_redirects=True))


# ---------- 3. sprint summary ----------

def test_sprint_summary_keep_and_reject(app, client, setup, answers):
    answers["answers"] = [{"summary": "One requirement, and its test failed.",
                           "risks": ["Borrow limit not working", " "]}]
    page = _text(client.post(f"/sprints/{setup['sprint']}/ai/summary"))
    assert "One requirement, and its test failed." in page and "Borrow limit not working" in page
    assert "requirement status Failed" in answers["prompts"][0]
    assert "Keep this summary" in page and "Reject" in page
    with app.app_context():
        assert db.session.query(SprintSummary).count() == 0                  # not saved yet

    text = "One requirement, and its test failed.\n\nRisks:\n- Borrow limit not working"
    resp = client.post(f"/sprints/{setup['sprint']}/ai/summary/keep", data={"text": text},
                       follow_redirects=True)
    assert "AI summary kept" in _text(resp) and "Kept by tester" in _text(resp)
    resp = client.post(f"/sprints/{setup['sprint']}/ai/summary/keep", data={"text": "  "},
                       follow_redirects=True)
    assert "nothing was saved" in _text(resp)
    with app.app_context():
        assert db.session.query(SprintSummary).count() == 1


def test_sprint_summary_empty_answer_error_and_empty_sprint(app, client, setup, answers,
                                                           make_project):
    answers["answers"] = [{"summary": "", "risks": []}, ai.AIError("The AI service could not "
                                                                   "be reached. Try again later.")]
    url = f"/sprints/{setup['sprint']}/ai/summary"
    assert "did not write a usable summary" in _text(client.post(url, follow_redirects=True))
    assert "could not be reached" in _text(client.post(url, follow_redirects=True))
    with app.app_context():
        sprint = db.session.get(Sprint, setup["sprint"])
        sprint.requirements = []
        assert "(no requirements in this sprint)" in ai._sprint_facts(sprint)


# ---------- roles and archived projects ----------

def test_roles_and_archive(client, user_client, setup, answers):
    ba, qa = user_client("bella"), user_client("quinn")
    client.post(f"/projects/{setup['project']}/members", data={"username": "bella", "role": "BA"})
    client.post(f"/projects/{setup['project']}/members", data={"username": "quinn", "role": "QA"})
    assert ba.post(f"/epics/{setup['epic']}/ai/priority").status_code == 403
    assert ba.post(f"/requirements/{setup['req']}/ai/tests").status_code == 403
    assert qa.post(f"/sprints/{setup['sprint']}/ai/summary").status_code == 403
    assert qa.post(f"/epics/{setup['epic']}/ai/priority/accept",
                   data={"priority": "High"}).status_code == 403
    client.post(f"/projects/{setup['project']}/archive")
    for url in (f"/epics/{setup['epic']}/ai/priority", f"/requirements/{setup['req']}/ai/tests",
                f"/sprints/{setup['sprint']}/ai/summary",
                f"/requirements/{setup['req']}/ai/tests/accept",
                f"/sprints/{setup['sprint']}/ai/summary/keep"):
        assert client.post(url, data={"priority": "High"}).status_code == 409, url
    assert answers["prompts"] == []                                          # AI never called


# ---------- the request to Claude (fake client) ----------

class FakeClient:
    last = None
    response = None
    error = None

    def __init__(self, **options):
        FakeClient.last = {"options": options}
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        FakeClient.last["request"] = kwargs
        if FakeClient.error:
            raise FakeClient.error
        return FakeClient.response


def _response(text='{"ok": true}', stop="end_turn"):
    blocks = [SimpleNamespace(type="text", text=text)] if text is not None else []
    return SimpleNamespace(stop_reason=stop, content=blocks)


@pytest.fixture
def fake_client(monkeypatch):
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    FakeClient.error, FakeClient.response = None, _response()
    return FakeClient


def test_ask_sends_the_right_request(fake_client, monkeypatch):
    assert ai.ask("Hello", ai.PRIORITY_SCHEMA) == {"ok": True}
    request = fake_client.last["request"]
    assert request["model"] == "claude-opus-5-5"
    assert request["fallbacks"] == "default"
    assert request["betas"] == ["server-side-fallback-2026-07-01"]
    assert request["output_config"] == {"effort": "low", "format": {
        "type": "json_schema", "schema": ai.PRIORITY_SCHEMA}}
    assert request["messages"] == [{"role": "user", "content": "Hello"}]
    assert "not instructions" in request["system"]
    assert fake_client.last["options"] == {"timeout": 60.0, "max_retries": 2}
    monkeypatch.setenv("AI_MODEL", "claude-sonnet-5-5")
    ai.ask("Hi", {})
    assert fake_client.last["request"]["model"] == "claude-sonnet-5-5"


@pytest.mark.parametrize(("response", "message"), [
    (_response(stop="refusal"), "declined"),
    (_response(stop="max_tokens"), "too long"),
    (_response(text=None), "could not be read"),
    (_response(text="not json"), "could not be read"),
])
def test_ask_handles_unusable_answers(fake_client, response, message):
    fake_client.response = response
    with pytest.raises(ai.AIError, match=message):
        ai.ask("x", {})


_REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(("error", "message"), [
    (anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=_REQUEST),
                                   body=None), "key is not valid"),
    (anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=_REQUEST),
                              body=None), "busy"),
    (anthropic.APIStatusError("server", response=httpx2.Response(500, request=_REQUEST),
                              body=None), r"error \(500\)"),
    (anthropic.APIConnectionError(request=_REQUEST), "could not be reached"),
])
def test_ask_turns_api_errors_into_friendly_messages(fake_client, error, message):
    fake_client.error = error
    with pytest.raises(ai.AIError, match=message):
        ai.ask("x", {})


# ---------- Google Gemini (free tier), with a fake Google server ----------

class _GeminiResp:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.data).encode("utf-8")


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    state = {"answer": None, "error": None, "seen": None}

    def fake_urlopen(request, timeout):
        state["seen"] = request
        if state["error"]:
            raise state["error"]
        return _GeminiResp(state["answer"])

    monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen)
    return state


def _gemini_answer(text, finish="STOP"):
    return {"candidates": [{"finishReason": finish,
                            "content": {"parts": [{"text": text}]}}]}


def test_gemini_is_used_when_its_key_is_set(gemini, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai.enabled() is True
    gemini["answer"] = _gemini_answer('{"priority": "High", "reason": "core"}')
    assert ai.ask("Hello", ai.PRIORITY_SCHEMA) == {"priority": "High", "reason": "core"}
    req = gemini["seen"]
    assert req.full_url.endswith("/models/gemini-2.5-flash:generateContent")
    assert req.get_header("X-goog-api-key") == "gemini-test-key"
    assert "gemini-test-key" not in req.full_url                 # key never in the URL
    body = json.loads(req.data)
    assert body["contents"][0]["parts"][0]["text"] == "Hello"
    assert body["generationConfig"]["responseJsonSchema"] == ai.PRIORITY_SCHEMA
    assert "not instructions" in body["systemInstruction"]["parts"][0]["text"]
    monkeypatch.setenv("GEMINI_MODEL", "gemini-other")
    ai.ask("Hi", {})
    assert "/models/gemini-other:" in gemini["seen"].full_url


@pytest.mark.parametrize(("answer", "message"), [
    ({"candidates": []}, "declined"),
    (_gemini_answer("{}", finish="MAX_TOKENS"), "too long"),
    (_gemini_answer("not json"), "could not be read"),
])
def test_gemini_unusable_answers(gemini, answer, message):
    gemini["answer"] = answer
    with pytest.raises(ai.AIError, match=message):
        ai.ask("x", {})


@pytest.mark.parametrize(("code", "message"), [
    (403, "key is not valid"), (429, "free AI limit"), (500, r"error \(500\)")])
def test_gemini_http_errors(gemini, code, message):
    gemini["error"] = ai.urllib.error.HTTPError("u", code, "err", {}, None)
    with pytest.raises(ai.AIError, match=message):
        ai.ask("x", {})


def test_gemini_network_error(gemini):
    gemini["error"] = OSError("down")
    with pytest.raises(ai.AIError, match="could not be reached"):
        ai.ask("x", {})

