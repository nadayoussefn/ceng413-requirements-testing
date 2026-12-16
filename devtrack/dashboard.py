"""Member 1: project dashboard (requirement coverage, pass rate per sprint, failed tests).

Every number is worked out from the data on each request (nothing is stored), so the
dashboard always shows the live status. The charts are plain HTML/CSS bars.
"""
from flask import Blueprint, render_template

from .db import db
from .models import NOT_RUN, Project, Sprint, TestCase
from .plans import _get_or_404

bp = Blueprint("dashboard", __name__)

# Requirement statuses in the order the chart shows them (rules in models.requirement_status).
REQUIREMENT_STATUSES = ("Passed", "In Progress", "Not Run", "Blocked", "Failed", "Not Covered")


def percent(part, whole):
    """Whole-number percentage, 0 when there is nothing to count."""
    return round(part * 100 / whole) if whole else 0


def project_metrics(project, tests, sprints):
    """All dashboard numbers for one project, as plain values the template can show."""
    requirements = [r for epic in project.epics for r in epic.requirements]
    total = len(requirements)

    status_counts = dict.fromkeys(REQUIREMENT_STATUSES, 0)
    for requirement in requirements:
        status_counts[requirement.test_status] += 1
    covered = total - status_counts["Not Covered"]

    run_tests = [t for t in tests if t.status != NOT_RUN]
    passed_tests = [t for t in run_tests if t.status == "Passed"]

    sprint_rows = []
    for sprint in sprints:
        in_sprint = len(sprint.requirements)
        verified = sum(1 for r in sprint.requirements if r.test_status == "Passed")
        sprint_rows.append({
            "sprint": sprint,
            "requirements": in_sprint,
            "verified": verified,
            "pass_rate": percent(verified, in_sprint),
        })

    return {
        "requirements": total,
        "covered": covered,
        "coverage": percent(covered, total),
        "status_counts": status_counts,
        "status_percents": {s: percent(n, total) for s, n in status_counts.items()},
        "tests": len(tests),
        "tests_run": len(run_tests),
        "test_pass_rate": percent(len(passed_tests), len(run_tests)),
        "sprints": sprint_rows,
        "failed_tests": [t for t in tests if t.status == "Failed"],
    }


@bp.route("/projects/<int:project_id>/dashboard")
def project_dashboard(project_id):
    """Read-only, so it also works for archived projects."""
    project = _get_or_404(Project, project_id)
    tests = (
        db.session.query(TestCase)
        .filter(TestCase.project_id == project.id)
        .order_by(TestCase.id)
        .all()
    )
    sprints = (
        db.session.query(Sprint)
        .filter(Sprint.project_id == project.id)
        .order_by(Sprint.start_date, Sprint.id)
        .all()
    )
    return render_template(
        "dashboard/dashboard.html",
        project=project,
        m=project_metrics(project, tests, sprints),
        statuses=REQUIREMENT_STATUSES,
    )
