"""Member 1 (bonus, slide 7): a role per project, checked on the server.

Every request that belongs to a project is checked here, before the page runs:
  - not a member of the project      -> 404 (you cannot even see it exists)
  - member, but the role is not allowed -> 403 ("A QA analyst cannot delete a requirement")
The whole permission table is RULES below, so it is easy to read and to test.
Pages not listed in RULES are view pages: every member may open them with GET, and any
other method needs the PM role (safe default for pages added later).
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .db import db
from .models import (
    ROLE_NAMES,
    ROLES,
    Attachment,
    Epic,
    Project,
    ProjectMember,
    Requirement,
    Sprint,
    TestCase,
    TestRun,
    TestStep,
    User,
)
from .plans import _get_or_404

bp = Blueprint("access", __name__)

PM, PM_BA, PM_QA = {"PM"}, {"PM", "BA"}, {"PM", "QA"}

# endpoint -> roles that may use it (GET form pages included)
RULES = {
    # Member 1: project and epics (PM), requirements (PM, BA)
    "plans.project_edit": PM, "plans.project_archive": PM, "plans.project_restore": PM,
    "plans.epic_new": PM, "plans.epic_edit": PM,
    "plans.requirement_new": PM_BA, "plans.requirement_edit": PM_BA,
    # Member 2: test cases, steps, links, copies and runs (PM, QA)
    "testing.test_new": PM_QA, "testing.test_edit": PM_QA, "testing.test_delete": PM_QA,
    "testing.link_add": PM_QA, "testing.link_remove": PM_QA, "testing.step_add": PM_QA,
    "testing.step_edit": PM_QA, "testing.step_delete": PM_QA, "testing.step_move": PM_QA,
    "testing.test_copy": PM_QA, "testing.test_run": PM_QA,
    # Member 3: sprints (PM)
    "sprints.sprint_new": PM, "sprints.sprint_assign_requirement": PM,
    "sprints.sprint_remove_requirement": PM, "sprints.sprint_change_state": PM,
    # members page (PM)
    "access.member_add": PM, "access.member_remove": PM, "access.member_role": PM,
    # evidence files on a test run (PM, QA); viewing them is for every member
    "evidence.evidence_upload": PM_QA,
    # AI helpers: priority and sprint summary (PM), test case drafts (PM, QA)
    "ai.epic_priority": PM, "ai.epic_priority_accept": PM,
    "ai.draft_tests": PM_QA, "ai.draft_tests_accept": PM_QA,
    "ai.sprint_summary": PM, "ai.sprint_summary_keep": PM,
}

# How to find the project from the URL. The first key present in the URL wins.
_FINDERS = (
    ("sprint_id", Sprint, lambda o: o.project),
    ("test_id", TestCase, lambda o: o.project),
    ("step_id", TestStep, lambda o: o.test_case.project),
    ("run_id", TestRun, lambda o: o.test_case.project),
    ("attachment_id", Attachment, lambda o: o.run.test_case.project),
    ("project_id", Project, lambda o: o),
    ("epic_id", Epic, lambda o: o.project),
    ("requirement_id", Requirement, lambda o: o.epic.project),
)


def project_from_url(view_args):
    """The project a URL belongs to, or None (no project in the URL, or the item is missing)."""
    for key, model, to_project in _FINDERS:
        if key in (view_args or {}):
            item = db.session.get(model, view_args[key])
            return to_project(item) if item is not None else None
    return None


def role_in(project, user):
    member = db.session.query(ProjectMember).filter_by(project_id=project.id,
                                                       user_id=user.id).first()
    return member.role if member else None


def allowed_roles(endpoint, method):
    if endpoint in RULES:
        return RULES[endpoint]
    return set(ROLES) if method in ("GET", "HEAD") else PM


@bp.before_app_request
def check_project_role():
    g.project_role = None
    if g.get("user") is None:
        return  # not logged in: auth already redirected, or it is a public page
    project = project_from_url(request.view_args)
    if project is None:
        return  # not a project page, or the item does not exist (the page itself says 404)
    role = role_in(project, g.user)
    if role is None:
        abort(404)
    if role not in allowed_roles(request.endpoint, request.method):
        abort(403, description=f"Your role in this project ({ROLE_NAMES[role]}) cannot do this.")
    g.project_role = role


# ---------- members page: the PM adds people as BA or QA ----------

def _members(project):
    return (db.session.query(ProjectMember).filter_by(project_id=project.id)
            .join(User).order_by(User.username).all())


def _render(project, errors=None, status=200):
    return render_template("access/members.html", project=project, members=_members(project),
                           roles=ROLES, role_names=ROLE_NAMES, errors=errors or []), status


def _pm_count(project):
    return db.session.query(ProjectMember).filter_by(project_id=project.id, role="PM").count()


@bp.route("/projects/<int:project_id>/members")
def member_list(project_id):
    return _render(_get_or_404(Project, project_id))


@bp.route("/projects/<int:project_id>/members", methods=["POST"])
def member_add(project_id):
    project = _get_or_404(Project, project_id)
    username = (request.form.get("username") or "").strip()
    role = request.form.get("role", "")
    user = db.session.query(User).filter_by(username=username).first()
    if role not in ROLES:
        return _render(project, ["Choose PM, BA or QA."], 400)
    if user is None:
        return _render(project, [f"No account called {username!r}. They must sign up first."], 400)
    if role_in(project, user):
        return _render(project, [f"{username} is already a member. Change their role below."], 400)
    db.session.add(ProjectMember(project=project, user=user, role=role))
    db.session.commit()
    flash(f"{username} added as {ROLE_NAMES[role]}.")
    return redirect(url_for("access.member_list", project_id=project.id))


def _member_or_404(project, user_id):
    member = db.session.query(ProjectMember).filter_by(project_id=project.id,
                                                       user_id=user_id).first()
    if member is None:
        abort(404)
    return member


@bp.route("/projects/<int:project_id>/members/<int:user_id>/role", methods=["POST"])
def member_role(project_id, user_id):
    project = _get_or_404(Project, project_id)
    member = _member_or_404(project, user_id)
    role = request.form.get("role", "")
    if role not in ROLES:
        return _render(project, ["Choose PM, BA or QA."], 400)
    if member.role == "PM" and role != "PM" and _pm_count(project) == 1:
        return _render(project, ["A project needs at least one PM."], 400)
    member.role = role
    db.session.commit()
    flash(f"{member.user.username} is now {ROLE_NAMES[role]}.")
    return redirect(url_for("access.member_list", project_id=project.id))


@bp.route("/projects/<int:project_id>/members/<int:user_id>/remove", methods=["POST"])
def member_remove(project_id, user_id):
    project = _get_or_404(Project, project_id)
    member = _member_or_404(project, user_id)
    if member.role == "PM" and _pm_count(project) == 1:
        return _render(project, ["A project needs at least one PM."], 400)
    name = member.user.username
    db.session.delete(member)
    db.session.commit()
    flash(f"{name} was removed from the project.")
    return redirect(url_for("access.member_list", project_id=project.id))
