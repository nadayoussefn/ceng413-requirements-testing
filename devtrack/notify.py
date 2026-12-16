"""Member 1: tell n8n when a test run fails (n8n then adds a Google Sheet row and emails the team).

Configured only by environment variables (VibeHub secrets):
    N8N_WEBHOOK_URL    the n8n "Webhook" node URL (must start with https://)
    N8N_WEBHOOK_TOKEN  shared secret, sent in the X-DevTrack-Token header
    APP_URL            optional public address of DevTrack, used for the link in the message
If N8N_WEBHOOK_URL is missing, nothing is sent and the app works as before.
The request is sent in a background thread with a short timeout, so a slow or
broken n8n never slows down or breaks the page.
"""
import json
import logging
import os
import threading
import urllib.request

from flask import url_for

log = logging.getLogger(__name__)
TIMEOUT_SECONDS = 5


def webhook_url():
    """The n8n webhook address, or "" when not configured (only https is accepted)."""
    url = os.environ.get("N8N_WEBHOOK_URL", "").strip()
    return url if url.startswith("https://") else ""


def run_link(run):
    """Absolute link to the run page, for the email."""
    path = url_for("testing.run_detail", run_id=run.id)
    base = os.environ.get("APP_URL", "").strip().rstrip("/")
    return base + path if base else url_for("testing.run_detail", run_id=run.id, _external=True)


def failed_run_payload(run, link):
    """Plain data about a failed run: one Google Sheet row / one email."""
    test = run.test_case
    requirements = test.requirements
    sprints = sorted({sprint.name for r in requirements for sprint in r.sprints})
    return {
        "event": "test_failed",
        "project": test.project.name,
        "test_code": test.code,
        "test_title": test.title,
        "requirements": ", ".join(f"{r.code} {r.title}" for r in requirements),
        "sprints": ", ".join(sprints),
        "failed_steps": ", ".join(str(s.position) for s in run.step_results if s.result == "Failed"),
        "executed_by": run.executed_by or "",
        "notes": run.notes or "",
        "executed_at": run.executed_at.isoformat(timespec="seconds"),
        "link": link,
    }


def _post(url, token, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "X-DevTrack-Token": token},
    )
    try:
        # The URL comes only from the environment and must be https (see webhook_url).
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310
            response.read()
    except OSError as exc:  # network errors, timeouts and HTTP errors
        log.warning("n8n webhook failed: %s", exc)


def notify_test_failed(run):
    """Send the failed run to n8n in the background. Returns True when a message was queued."""
    url = webhook_url()
    if not url:
        return False
    payload = failed_run_payload(run, run_link(run))
    token = os.environ.get("N8N_WEBHOOK_TOKEN", "")
    threading.Thread(target=_post, args=(url, token, payload), daemon=True).start()
    return True
