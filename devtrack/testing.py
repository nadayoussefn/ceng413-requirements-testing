"""Member 2 (Tests): test cases, steps, links, copies and runs.

FR-09 create, edit and delete test cases     FR-10 link test cases to requirements
FR-11 ordered test steps                     FR-12 copy a test case
FR-13 run a test and record the results      FR-18 test status from the latest run
FR-19 requirement status from its tests      FR-20 execution history
(The two status rules live in models.py so every module can use them.)
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from . import storage
from .db import db
from .models import (
    NOT_RUN,
    TEST_RESULTS,
    Epic,
    Project,
    Requirement,
    TestCase,
    TestRun,
    TestRunStep,
    TestStep,
    evidence_keys,
)
from .notify import notify_test_failed
from .plans import _get_or_404, _not_archived, _text

bp = Blueprint("testing", __name__)


# ---------- small helpers ----------

def _test_fields():
    title, err1 = _text("title", 200, required=True)
    description, err2 = _text("description", 5000)
    preconditions, err3 = _text("preconditions", 5000)
    errors = [e for e in (err1, err2, err3) if e]
    return {"title": title, "description": description, "preconditions": preconditions}, errors


def _step_fields():
    action, err1 = _text("action", 2000, required=True)
    expected, err2 = _text("expected_result", 2000)
    return action, expected, [e for e in (err1, err2) if e]


def _project_of(test):
    """Every test made through the app has a project; older rows may not."""
    if test.project is None:
        abort(404)
    return test.project


def _renumber(test):
    """Keep step numbers 1, 2, 3 ... with no gaps."""
    for number, step in enumerate(test.steps, start=1):
        step.position = number


def _detail(test):
    return redirect(url_for("testing.test_detail", test_id=test.id))


def _render_detail(test, errors=None, status=200):
    project = _project_of(test)
    linked = {r.id for r in test.requirements}
    linkable = (
        db.session.query(Requirement).join(Epic)
        .filter(Epic.project_id == project.id)
        .order_by(Requirement.id)
        .all()
    )
    return render_template("testing/test_detail.html", test=test, project=project,
                           linkable=[r for r in linkable if r.id not in linked],
                           errors=errors or []), status


# ---------- FR-09: test cases ----------

@bp.route("/projects/<int:project_id>/tests")
def test_list(project_id):
    """All test cases of a project, with their current status (FR-18)."""
    project = _get_or_404(Project, project_id)
    tests = (
        db.session.query(TestCase)
        .filter(TestCase.project_id == project.id)
        .order_by(TestCase.id)
        .all()
    )
    status = request.args.get("status", "")
    if status:
        tests = [t for t in tests if t.status == status]
    return render_template("testing/test_list.html", project=project, tests=tests,
                           statuses=TEST_RESULTS + (NOT_RUN,), selected=status)


@bp.route("/projects/<int:project_id>/tests/new", methods=["GET", "POST"])
def test_new(project_id):
    project = _get_or_404(Project, project_id)
    _not_archived(project)
    if request.method == "POST":
        fields, errors = _test_fields()
        if errors:
            return render_template("testing/test_form.html", project=project, test=None,
                                   errors=errors, form=request.form), 400
        test = TestCase(project=project, **fields)
        db.session.add(test)
        db.session.commit()
        flash(f"{test.code} created. Now add its steps.")
        return _detail(test)
    return render_template("testing/test_form.html", project=project, test=None, errors=[], form={})


@bp.route("/tests/<int:test_id>")
def test_detail(test_id):
    return _render_detail(_get_or_404(TestCase, test_id))


@bp.route("/tests/<int:test_id>/edit", methods=["GET", "POST"])
def test_edit(test_id):
    test = _get_or_404(TestCase, test_id)
    project = _project_of(test)
    _not_archived(project)
    if request.method == "POST":
        fields, errors = _test_fields()
        if errors:
            return render_template("testing/test_form.html", project=project, test=test,
                                   errors=errors, form=request.form), 400
        for key, value in fields.items():
            setattr(test, key, value)
        db.session.commit()
        flash(f"{test.code} saved.")
        return _detail(test)
    form = {"title": test.title, "description": test.description,
            "preconditions": test.preconditions}
    return render_template("testing/test_form.html", project=project, test=test, errors=[],
                           form=form)


@bp.route("/tests/<int:test_id>/delete", methods=["POST"])
def test_delete(test_id):
    """Deletes the test case with its steps and run history. Links to requirements go too."""
    test = _get_or_404(TestCase, test_id)
    project = _project_of(test)
    _not_archived(project)
    code = test.code
    files = evidence_keys([test])
    db.session.delete(test)
    db.session.commit()
    storage.delete_objects(files)
    flash(f"{code} deleted.")
    return redirect(url_for("testing.test_list", project_id=project.id))


# ---------- FR-10: links to requirements ----------

@bp.route("/tests/<int:test_id>/links", methods=["POST"])
def link_add(test_id):
    test = _get_or_404(TestCase, test_id)
    project = _project_of(test)
    _not_archived(project)
    requirement = db.session.get(Requirement, request.form.get("requirement_id", type=int) or 0)
    if requirement is None or requirement.epic.project_id != project.id:
        return _render_detail(test, ["Choose a requirement from this project."], 400)
    if requirement not in test.requirements:
        test.requirements.append(requirement)
        db.session.commit()
        flash(f"{test.code} now covers {requirement.code}.")
    return _detail(test)


@bp.route("/tests/<int:test_id>/links/<int:requirement_id>/delete", methods=["POST"])
def link_remove(test_id, requirement_id):
    test = _get_or_404(TestCase, test_id)
    _not_archived(_project_of(test))
    requirement = _get_or_404(Requirement, requirement_id)
    if requirement in test.requirements:
        test.requirements.remove(requirement)
        db.session.commit()
        flash(f"{test.code} no longer covers {requirement.code}.")
    return _detail(test)


# ---------- FR-11: ordered steps ----------

@bp.route("/tests/<int:test_id>/steps", methods=["POST"])
def step_add(test_id):
    test = _get_or_404(TestCase, test_id)
    _not_archived(_project_of(test))
    action, expected, errors = _step_fields()
    if errors:
        return _render_detail(test, errors, 400)
    test.steps.append(TestStep(position=len(test.steps) + 1, action=action,
                               expected_result=expected))
    db.session.commit()
    flash("Step added.")
    return _detail(test)


@bp.route("/steps/<int:step_id>/edit", methods=["GET", "POST"])
def step_edit(step_id):
    step = _get_or_404(TestStep, step_id)
    _not_archived(_project_of(step.test_case))
    if request.method == "POST":
        action, expected, errors = _step_fields()
        if errors:
            return render_template("testing/step_form.html", step=step, errors=errors,
                                   form=request.form), 400
        step.action, step.expected_result = action, expected
        db.session.commit()
        flash(f"Step {step.position} saved.")
        return _detail(step.test_case)
    form = {"action": step.action, "expected_result": step.expected_result}
    return render_template("testing/step_form.html", step=step, errors=[], form=form)


@bp.route("/steps/<int:step_id>/delete", methods=["POST"])
def step_delete(step_id):
    step = _get_or_404(TestStep, step_id)
    test = step.test_case
    _not_archived(_project_of(test))
    test.steps.remove(step)
    _renumber(test)
    db.session.commit()
    flash("Step deleted.")
    return _detail(test)


@bp.route("/steps/<int:step_id>/move", methods=["POST"])
def step_move(step_id):
    """Swap a step with the one above (direction=up) or below (direction=down)."""
    step = _get_or_404(TestStep, step_id)
    test = step.test_case
    _not_archived(_project_of(test))
    steps = list(test.steps)
    index = steps.index(step)
    other = index - 1 if request.form.get("direction") == "up" else index + 1
    if 0 <= other < len(steps):
        steps[index].position, steps[other].position = steps[other].position, steps[index].position
        db.session.commit()
    return _detail(test)


# ---------- FR-12: copy ----------

@bp.route("/tests/<int:test_id>/copy", methods=["POST"])
def test_copy(test_id):
    """Copies title, texts, steps and requirement links. Run history is not copied."""
    source = _get_or_404(TestCase, test_id)
    project = _project_of(source)
    _not_archived(project)
    copy = TestCase(
        project=project,
        title=f"Copy of {source.title}"[:200],
        description=source.description,
        preconditions=source.preconditions,
        requirements=list(source.requirements),
        steps=[TestStep(position=s.position, action=s.action, expected_result=s.expected_result)
               for s in source.steps],
    )
    db.session.add(copy)
    db.session.commit()
    flash(f"{copy.code} is a copy of {source.code}.")
    return _detail(copy)


# ---------- FR-13: run a test, FR-18 result worked out from the steps ----------

def _overall(step_results):
    """FR-18: any failed step fails the run; otherwise any blocked step blocks it."""
    if "Failed" in step_results:
        return "Failed"
    if "Blocked" in step_results:
        return "Blocked"
    return "Passed"


@bp.route("/tests/<int:test_id>/run", methods=["GET", "POST"])
def test_run(test_id):
    test = _get_or_404(TestCase, test_id)
    project = _project_of(test)
    _not_archived(project)
    if request.method == "GET":
        return render_template("testing/run_form.html", test=test, project=project,
                               results=TEST_RESULTS, errors=[], form={})

    errors = []
    executed_by, err = _text("executed_by", 120)
    errors += [err] if err else []
    notes, err = _text("notes", 5000)
    errors += [err] if err else []

    step_results = []
    for step in test.steps:
        result = request.form.get(f"step_{step.id}_result", "")
        if result not in TEST_RESULTS:
            errors.append(f"Choose Passed, Failed or Blocked for step {step.position}.")
        actual, err = _text(f"step_{step.id}_actual", 2000)
        if err:
            errors.append(f"Step {step.position}: actual result must be at most 2000 characters.")
        step_results.append(TestRunStep(position=step.position, action=step.action,
                                        expected_result=step.expected_result, result=result,
                                        actual_result=actual))

    if test.steps:
        overall = _overall([s.result for s in step_results])
    else:
        overall = request.form.get("result", "")
        if overall not in TEST_RESULTS:
            errors.append("Choose Passed, Failed or Blocked.")

    if errors:
        return render_template("testing/run_form.html", test=test, project=project,
                               results=TEST_RESULTS, errors=errors, form=request.form), 400

    run = TestRun(test_case=test, result=overall, executed_by=executed_by, notes=notes,
                  step_results=step_results)
    db.session.add(run)
    db.session.commit()
    if overall == "Failed":
        notify_test_failed(run)  # Member 1: n8n -> Google Sheet + team email
    flash(f"Run recorded: {test.code} {overall}.")
    return redirect(url_for("testing.run_detail", run_id=run.id))


# ---------- FR-20: execution history ----------

@bp.route("/runs/<int:run_id>")
def run_detail(run_id):
    run = _get_or_404(TestRun, run_id)
    return render_template("testing/run_detail.html", run=run, test=run.test_case,
                           project=_project_of(run.test_case))
