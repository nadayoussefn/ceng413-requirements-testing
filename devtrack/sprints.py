"""Member 3: sprint management and live board."""

from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from .db import db
from .models import SPRINT_STATES, Epic, Project, Requirement, Sprint
from .plans import _get_or_404, _not_archived, _text

bp = Blueprint("sprints", __name__)

# FR-22: one board column per requirement test status, in this order.
BOARD_COLUMNS = ("Not Covered", "Not Run", "In Progress", "Passed", "Failed", "Blocked")


def sprint_board(sprint):
    """FR-21 and FR-22: the sprint's requirements grouped by live test status.

    Statuses are worked out from the latest test runs on every page load, so the board
    changes as soon as QA saves a result (FR-23).
    """
    columns = {status: [] for status in BOARD_COLUMNS}
    for requirement in sprint.requirements:
        columns[requirement.test_status].append(requirement)
    total = len(sprint.requirements)
    verified = len(columns["Passed"])
    return {"columns": columns, "total": total, "verified": verified,
            "percent": round(verified * 100 / total) if total else 0}


@bp.route("/projects/<int:project_id>/sprints")
def sprint_list(project_id):
    project = _get_or_404(Project, project_id)

    sprints = (
        db.session.query(Sprint)
        .filter_by(project_id=project.id)
        .order_by(Sprint.start_date, Sprint.id)
        .all()
    )

    return render_template(
        "sprints/sprint_list.html",
        project=project,
        sprints=sprints,
    )


@bp.route("/projects/<int:project_id>/sprints/new", methods=["GET", "POST"])
def sprint_new(project_id):
    project = _get_or_404(Project, project_id)
    _not_archived(project)

    if request.method == "POST":
        name, error = _text("name", 120, required=True)
        errors = [error] if error else []

        start_date = None
        end_date = None

        try:
            start_date = date.fromisoformat(request.form.get("start_date", ""))
            end_date = date.fromisoformat(request.form.get("end_date", ""))
        except ValueError:
            errors.append("Valid start and end dates are required.")

        if start_date and end_date and end_date < start_date:
            errors.append("End date cannot be before start date.")

        if errors:
            return render_template(
                "sprints/sprint_form.html",
                project=project,
                errors=errors,
                form=request.form,
            ), 400

        sprint = Sprint(
            project_id=project.id,
            name=name,
            start_date=start_date,
            end_date=end_date,
        )

        db.session.add(sprint)
        db.session.commit()

        flash("Sprint created.")
        return redirect(
            url_for("sprints.sprint_list", project_id=project.id)
        )

    return render_template(
        "sprints/sprint_form.html",
        project=project,
        errors=[],
        form={},
    )


@bp.route("/sprints/<int:sprint_id>")
def sprint_detail(sprint_id):
    sprint = _get_or_404(Sprint, sprint_id)
    project = sprint.project

    requirements = (
        db.session.query(Requirement)
        .join(Epic)
        .filter(Epic.project_id == project.id)
        .order_by(Requirement.id)
        .all()
    )

    available_requirements = [
        requirement
        for requirement in requirements
        if requirement not in sprint.requirements
    ]

    return render_template(
        "sprints/sprint_detail.html",
        sprint=sprint,
        project=project,
        available_requirements=available_requirements,
        sprint_states=SPRINT_STATES,
        board=sprint_board(sprint),
    )

@bp.route(
    "/sprints/<int:sprint_id>/requirements/<int:requirement_id>/assign",
    methods=["POST"],
)
def sprint_assign_requirement(sprint_id, requirement_id):
    sprint = _get_or_404(Sprint, sprint_id)
    _not_archived(sprint.project)

    requirement = _get_or_404(Requirement, requirement_id)

    if requirement.epic.project_id != sprint.project_id:
        flash("Requirement belongs to another project.")
        return redirect(
            url_for("sprints.sprint_detail", sprint_id=sprint.id)
        )

    if requirement not in sprint.requirements:
        sprint.requirements.append(requirement)
        db.session.commit()
        flash("Requirement assigned to sprint.")

    return redirect(
        url_for("sprints.sprint_detail", sprint_id=sprint.id)
    )


@bp.route(
    "/sprints/<int:sprint_id>/requirements/<int:requirement_id>/remove",
    methods=["POST"],
)
def sprint_remove_requirement(sprint_id, requirement_id):
    sprint = _get_or_404(Sprint, sprint_id)
    _not_archived(sprint.project)

    requirement = _get_or_404(Requirement, requirement_id)

    if requirement in sprint.requirements:
        sprint.requirements.remove(requirement)
        db.session.commit()
        flash("Requirement removed from sprint.")

    return redirect(
        url_for("sprints.sprint_detail", sprint_id=sprint.id)
    )


@bp.route("/sprints/<int:sprint_id>/state", methods=["POST"])
def sprint_change_state(sprint_id):
    sprint = _get_or_404(Sprint, sprint_id)
    _not_archived(sprint.project)

    state = request.form.get("state", "")

    if state not in SPRINT_STATES:
        flash("Invalid sprint state.")
    else:
        sprint.state = state
        db.session.commit()
        flash("Sprint state updated.")

    return redirect(
        url_for("sprints.sprint_detail", sprint_id=sprint.id)
    )