"""Member 1 (Plans): projects, epics and requirements. FR-01 to FR-08."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .db import db
from .models import PRIORITIES, Epic, Project, ProjectMember, Requirement

bp = Blueprint("plans", __name__)


# ---------- small helpers ----------

def _get_or_404(model, item_id):
    item = db.session.get(model, item_id)
    if item is None:
        abort(404)
    return item


def _text(name, max_len, required=False):
    """Read a form field, trim it, and check it. Returns (value, error)."""
    value = (request.form.get(name) or "").strip()
    if required and not value:
        return value, f"{name.replace('_', ' ').capitalize()} is required."
    if len(value) > max_len:
        return value, f"{name.replace('_', ' ').capitalize()} must be at most {max_len} characters."
    return value, None


def _priority():
    value = request.form.get("priority", "Medium")
    if value not in PRIORITIES:
        return value, "Priority must be High, Medium or Low."
    return value, None


def _not_archived(project):
    """An archived project is read-only."""
    if project.archived:
        abort(409, description="This project is archived. Restore it before changing it.")


# ---------- FR-01..03: projects ----------

@bp.route("/projects")
def project_list():
    show_archived = request.args.get("archived") == "1"
    projects = (
        db.session.query(Project)
        .join(ProjectMember)
        .filter(ProjectMember.user_id == g.user.id)  # only projects you are a member of
        .filter(Project.archived.is_(show_archived))
        .order_by(Project.id)
        .all()
    )
    return render_template("plans/project_list.html", projects=projects, show_archived=show_archived)


@bp.route("/projects/new", methods=["GET", "POST"])
def project_new():
    """FR-01: create a project."""
    if request.method == "POST":
        name, err1 = _text("name", 120, required=True)
        description, err2 = _text("description", 5000)
        errors = [e for e in (err1, err2) if e]
        if errors:
            return render_template("plans/project_form.html", project=None, errors=errors,
                                   form=request.form), 400
        project = Project(name=name, description=description)
        db.session.add(project)
        db.session.add(ProjectMember(project=project, user=g.user, role="PM"))  # creator is PM
        db.session.commit()
        flash("Project created.")
        return redirect(url_for("plans.project_detail", project_id=project.id))
    return render_template("plans/project_form.html", project=None, errors=[], form={})


@bp.route("/projects/<int:project_id>")
def project_detail(project_id):
    project = _get_or_404(Project, project_id)
    return render_template("plans/project_detail.html", project=project, priorities=PRIORITIES,
                           errors=[])


@bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
def project_edit(project_id):
    """FR-02: edit a project."""
    project = _get_or_404(Project, project_id)
    _not_archived(project)
    if request.method == "POST":
        name, err1 = _text("name", 120, required=True)
        description, err2 = _text("description", 5000)
        errors = [e for e in (err1, err2) if e]
        if errors:
            return render_template("plans/project_form.html", project=project, errors=errors,
                                   form=request.form), 400
        project.name = name
        project.description = description
        db.session.commit()
        flash("Project saved.")
        return redirect(url_for("plans.project_detail", project_id=project.id))
    return render_template("plans/project_form.html", project=project, errors=[],
                           form={"name": project.name, "description": project.description})


@bp.route("/projects/<int:project_id>/archive", methods=["POST"])
def project_archive(project_id):
    """FR-03: archive (hide) a project. Nothing is deleted."""
    project = _get_or_404(Project, project_id)
    project.archived = True
    db.session.commit()
    flash("Project archived.")
    return redirect(url_for("plans.project_list"))


@bp.route("/projects/<int:project_id>/restore", methods=["POST"])
def project_restore(project_id):
    project = _get_or_404(Project, project_id)
    project.archived = False
    db.session.commit()
    flash("Project restored.")
    return redirect(url_for("plans.project_detail", project_id=project.id))


# ---------- FR-04: epics with priority ----------

@bp.route("/projects/<int:project_id>/epics", methods=["POST"])
def epic_new(project_id):
    project = _get_or_404(Project, project_id)
    _not_archived(project)
    title, err1 = _text("title", 200, required=True)
    description, err2 = _text("description", 5000)
    priority, err3 = _priority()
    errors = [e for e in (err1, err2, err3) if e]
    if errors:
        return render_template("plans/project_detail.html", project=project,
                               priorities=PRIORITIES, errors=errors), 400
    db.session.add(Epic(project=project, title=title, description=description, priority=priority))
    db.session.commit()
    flash("Epic added.")
    return redirect(url_for("plans.project_detail", project_id=project.id))


@bp.route("/epics/<int:epic_id>/edit", methods=["GET", "POST"])
def epic_edit(epic_id):
    epic = _get_or_404(Epic, epic_id)
    _not_archived(epic.project)
    if request.method == "POST":
        title, err1 = _text("title", 200, required=True)
        description, err2 = _text("description", 5000)
        priority, err3 = _priority()
        errors = [e for e in (err1, err2, err3) if e]
        if errors:
            return render_template("plans/epic_form.html", epic=epic, priorities=PRIORITIES,
                                   errors=errors, form=request.form), 400
        epic.title, epic.description, epic.priority = title, description, priority
        db.session.commit()
        flash("Epic saved.")
        return redirect(url_for("plans.project_detail", project_id=epic.project_id))
    form = {"title": epic.title, "description": epic.description, "priority": epic.priority}
    return render_template("plans/epic_form.html", epic=epic, priorities=PRIORITIES, errors=[],
                           form=form)


# ---------- FR-05..08: requirements ----------

def _requirement_fields():
    title, err1 = _text("title", 200, required=True)
    description, err2 = _text("description", 5000)
    criteria, err3 = _text("acceptance_criteria", 5000, required=True)
    errors = [e for e in (err1, err2, err3) if e]
    return {"title": title, "description": description, "acceptance_criteria": criteria}, errors


@bp.route("/epics/<int:epic_id>/requirements/new", methods=["GET", "POST"])
def requirement_new(epic_id):
    """FR-05: write a requirement under an epic, with acceptance criteria."""
    epic = _get_or_404(Epic, epic_id)
    _not_archived(epic.project)
    if request.method == "POST":
        fields, errors = _requirement_fields()
        if errors:
            return render_template("plans/requirement_form.html", epic=epic, requirement=None,
                                   errors=errors, form=request.form), 400
        requirement = Requirement(epic=epic, **fields)
        db.session.add(requirement)
        db.session.commit()
        flash(f"{requirement.code} created.")
        return redirect(url_for("plans.requirement_detail", requirement_id=requirement.id))
    return render_template("plans/requirement_form.html", epic=epic, requirement=None, errors=[],
                           form={})


@bp.route("/requirements/<int:requirement_id>")
def requirement_detail(requirement_id):
    """FR-08: shows the tests linked to this requirement."""
    requirement = _get_or_404(Requirement, requirement_id)
    return render_template("plans/requirement_detail.html", requirement=requirement)


@bp.route("/requirements/<int:requirement_id>/edit", methods=["GET", "POST"])
def requirement_edit(requirement_id):
    """FR-06: keep a requirement up to date."""
    requirement = _get_or_404(Requirement, requirement_id)
    _not_archived(requirement.epic.project)
    if request.method == "POST":
        fields, errors = _requirement_fields()
        if errors:
            return render_template("plans/requirement_form.html", epic=requirement.epic,
                                   requirement=requirement, errors=errors, form=request.form), 400
        for key, value in fields.items():
            setattr(requirement, key, value)
        db.session.commit()
        flash(f"{requirement.code} saved.")
        return redirect(url_for("plans.requirement_detail", requirement_id=requirement.id))
    form = {"title": requirement.title, "description": requirement.description,
            "acceptance_criteria": requirement.acceptance_criteria}
    return render_template("plans/requirement_form.html", epic=requirement.epic,
                           requirement=requirement, errors=[], form=form)


@bp.route("/projects/<int:project_id>/requirements")
def requirement_list(project_id):
    """FR-07: list and filter requirements by epic, priority or a search word."""
    project = _get_or_404(Project, project_id)
    epic_id = request.args.get("epic", type=int)
    priority = request.args.get("priority", "")
    search = (request.args.get("q") or "").strip()

    query = db.session.query(Requirement).join(Epic).filter(Epic.project_id == project.id)
    if epic_id:
        query = query.filter(Epic.id == epic_id)
    if priority in PRIORITIES:
        query = query.filter(Epic.priority == priority)
    if search:
        like = f"%{search}%"
        query = query.filter(Requirement.title.ilike(like) | Requirement.description.ilike(like))
    requirements = query.order_by(Requirement.id).all()

    return render_template("plans/requirement_list.html", project=project,
                           requirements=requirements, priorities=PRIORITIES,
                           selected={"epic": epic_id, "priority": priority, "q": search})
