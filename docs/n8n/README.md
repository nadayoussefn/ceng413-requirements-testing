# n8n: failed test -> Google Sheet row + team email

When a test run is saved as **Failed**, DevTrack sends one JSON message (a webhook) to n8n.
The n8n workflow in `devtrack-test-failed.workflow.json` then adds a row to a Google Sheet
and emails the team. If n8n is not configured, DevTrack works exactly as before.

## What DevTrack sends

`POST` to `N8N_WEBHOOK_URL`, header `X-DevTrack-Token: <N8N_WEBHOOK_TOKEN>`, body:

| Field | Example |
| --- | --- |
| `event` | `test_failed` |
| `project` | `Library App` |
| `test_code`, `test_title` | `TC-4`, `Fourth borrow is refused` |
| `requirements` | `REQ-1 Borrow max 3 books` |
| `sprints` | `Sprint 1` |
| `failed_steps` | `2` (step numbers) |
| `executed_by`, `executed_at` | `Member 2`, `2026-12-16T10:30:00+00:00` |
| `notes` | `fourth borrow was allowed` |
| `link` | link to the run page |

Code: `devtrack/notify.py` (called from `test_run` in `devtrack/testing.py`). Tests: `tests/test_notify.py`.

## Set up

1. In n8n: **Workflows -> Import from file** and choose `devtrack-test-failed.workflow.json`.
2. **DevTrack webhook** node: create a *Header Auth* credential with name `X-DevTrack-Token`
   and a long random value. Copy the node's **Production URL**.
3. **Add row to Google Sheet** node: connect your Google account, pick the sheet. Put these
   column headers in row 1 of the sheet: `event, project, test_code, test_title, requirements,
   sprints, failed_steps, executed_by, notes, executed_at, link`.
4. **Email the team** node: connect Gmail and put the team's email addresses in *To*.
5. **Activate** the workflow.
6. In VibeHub, service settings -> Environment variables, add as type **Secret**:
   `N8N_WEBHOOK_URL` (the Production URL) and `N8N_WEBHOOK_TOKEN` (the same value as in step 2).
   Optional plain variable: `APP_URL=https://ceng-413-220212340.okan-uni.atptech.services`.
   Redeploy so the app reads them.
7. Try it: run any test and set a step to **Failed**. A row and an email should appear.
