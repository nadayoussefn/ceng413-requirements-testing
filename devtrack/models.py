"""Database tables.

Member 1 (Plans) owns Project, Epic and Requirement.
Member 2 (Tests) extends TestCase (steps, runs, results).
Member 3 (Sprints) adds Sprint.
"""
from datetime import UTC, datetime

from .db import db

PRIORITIES = ("High", "Medium", "Low")


def _now():
    return datetime.now(UTC)


# Many-to-many link: one requirement can have many tests, one test can cover
# many requirements (FR-08 shows this link on the requirement page).
requirement_test_case = db.Table(
    "requirement_test_case",
    db.Column("requirement_id", db.ForeignKey("requirement.id"), primary_key=True),
    db.Column("test_case_id", db.ForeignKey("test_case.id"), primary_key=True),
)


class Project(db.Model):
    """FR-01..03: a project. Archived projects are hidden, never deleted."""

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, default="")
    archived = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=_now)

    epics = db.relationship(
        "Epic", back_populates="project", order_by="Epic.id", cascade="all, delete-orphan"
    )


class Epic(db.Model):
    """FR-04: a big goal inside a project, with a priority."""

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.ForeignKey("project.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    priority = db.Column(db.String(10), nullable=False, default="Medium")

    project = db.relationship("Project", back_populates="epics")
    requirements = db.relationship(
        "Requirement", back_populates="epic", order_by="Requirement.id", cascade="all, delete-orphan"
    )


class Requirement(db.Model):
    """FR-05..08: a functional requirement under an epic."""

    id = db.Column(db.Integer, primary_key=True)
    epic_id = db.Column(db.ForeignKey("epic.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    acceptance_criteria = db.Column(db.Text, default="")
    updated_at = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)

    epic = db.relationship("Epic", back_populates="requirements")
    test_cases = db.relationship(
        "TestCase", secondary=requirement_test_case, back_populates="requirements"
    )

    @property
    def code(self):
        """A readable id like REQ-7."""
        return f"REQ-{self.id}"

    @property
    def test_status(self):
        """FR-19 (Member 2): status worked out from the linked tests. Never stored."""
        return requirement_status(self.test_cases)


# ---------- Member 2 (Tests): FR-09..13 and FR-18..20 ----------

TEST_RESULTS = ("Passed", "Failed", "Blocked")
NOT_RUN = "Not Run"


def requirement_status(test_cases):
    """FR-19: one status for a requirement, from the latest result of each linked test.

    No tests -> Not Covered; any Failed -> Failed; any Blocked -> Blocked;
    all Passed -> Passed; some Passed -> In Progress; none run yet -> Not Run.
    """
    statuses = [t.status for t in test_cases]
    if not statuses:
        return "Not Covered"
    if "Failed" in statuses:
        return "Failed"
    if "Blocked" in statuses:
        return "Blocked"
    if all(s == "Passed" for s in statuses):
        return "Passed"
    if "Passed" in statuses:
        return "In Progress"
    return NOT_RUN


class TestCase(db.Model):
    """FR-09: a test case in a project, with ordered steps and a run history."""

    __tablename__ = "test_case"
    __test__ = False  # tell pytest this is not a test class

    id = db.Column(db.Integer, primary_key=True)
    # Nullable only because rows made before FR-09 have no project. New ones always do.
    project_id = db.Column(db.ForeignKey("project.id"), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    preconditions = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=_now)

    project = db.relationship("Project")
    requirements = db.relationship(
        "Requirement", secondary=requirement_test_case, back_populates="test_cases"
    )
    steps = db.relationship(
        "TestStep", back_populates="test_case", order_by="TestStep.position",
        cascade="all, delete-orphan"
    )
    runs = db.relationship(
        "TestRun", back_populates="test_case", order_by="TestRun.id.desc()",
        cascade="all, delete-orphan"
    )

    @property
    def code(self):
        """A readable id like TC-3."""
        return f"TC-{self.id}"

    @property
    def latest_run(self):
        return self.runs[0] if self.runs else None

    @property
    def status(self):
        """FR-18: the result of the latest run, or Not Run. Never stored."""
        return self.latest_run.result if self.latest_run else NOT_RUN


class TestStep(db.Model):
    """FR-11: one numbered step of a test case."""

    __test__ = False

    id = db.Column(db.Integer, primary_key=True)
    test_case_id = db.Column(db.ForeignKey("test_case.id"), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    action = db.Column(db.Text, nullable=False)
    expected_result = db.Column(db.Text, default="")

    test_case = db.relationship("TestCase", back_populates="steps")


class TestRun(db.Model):
    """FR-13 and FR-20: one execution of a test case. Runs are kept as history."""

    __test__ = False

    id = db.Column(db.Integer, primary_key=True)
    test_case_id = db.Column(db.ForeignKey("test_case.id"), nullable=False)
    result = db.Column(db.String(10), nullable=False)
    executed_by = db.Column(db.String(120), default="")
    notes = db.Column(db.Text, default="")
    executed_at = db.Column(db.DateTime(timezone=True), default=_now)

    test_case = db.relationship("TestCase", back_populates="runs")
    step_results = db.relationship(
        "TestRunStep", back_populates="run", order_by="TestRunStep.position",
        cascade="all, delete-orphan"
    )


class TestRunStep(db.Model):
    """FR-13: the result of one step in a run. Keeps a copy of the step text, so
    editing the test later does not change the history."""

    __test__ = False

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.ForeignKey("test_run.id"), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    action = db.Column(db.Text, nullable=False)
    expected_result = db.Column(db.Text, default="")
    result = db.Column(db.String(10), nullable=False)
    actual_result = db.Column(db.Text, default="")

    run = db.relationship("TestRun", back_populates="step_results")


sprint_requirement = db.Table(
    "sprint_requirement",
    db.Column("sprint_id", db.ForeignKey("sprint.id"), primary_key=True),
    db.Column("requirement_id", db.ForeignKey("requirement.id"), primary_key=True),
)

SPRINT_STATES = ("Planned", "Active", "Completed")


class Sprint(db.Model):
    """FR-14 to FR-17: sprint management."""

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    state = db.Column(db.String(20), nullable=False, default="Planned")

    project = db.relationship("Project", backref="sprints")
    requirements = db.relationship(
        "Requirement",
        secondary=sprint_requirement,
        backref="sprints",
    )


# ---------- Member 1 (bonus): login and a role per project ----------

ROLES = ("PM", "BA", "QA")
ROLE_NAMES = {"PM": "Manager / PM", "BA": "Business analyst", "QA": "QA analyst"}


class User(db.Model):
    """A person who can log in. Only a hash of the password is stored, never the password."""

    __tablename__ = "app_user"  # "user" is a reserved word in PostgreSQL

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_now)

    memberships = db.relationship("ProjectMember", back_populates="user",
                                  cascade="all, delete-orphan")


class ProjectMember(db.Model):
    """A user's role (PM, BA or QA) in one project. One role per user per project."""

    __tablename__ = "project_member"
    __table_args__ = (db.UniqueConstraint("project_id", "user_id"),)

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.ForeignKey("project.id"), nullable=False)
    user_id = db.Column(db.ForeignKey("app_user.id"), nullable=False)
    role = db.Column(db.String(2), nullable=False)

    project = db.relationship("Project", backref=db.backref("members", cascade="all, delete-orphan"))
    user = db.relationship("User", back_populates="memberships")

    @property
    def role_name(self):
        return ROLE_NAMES[self.role]


# ---------- Member 1 (bonus): evidence files on a test run ----------

class Attachment(db.Model):
    """A screenshot or file attached to a test run as evidence. The bytes are in RustFS."""

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.ForeignKey("test_run.id"), nullable=False)
    filename = db.Column(db.String(120), nullable=False)      # shown to people, cleaned
    content_type = db.Column(db.String(60), nullable=False)
    size = db.Column(db.Integer, nullable=False)
    object_key = db.Column(db.String(200), nullable=False, unique=True)
    uploaded_by = db.Column(db.String(40), default="")
    created_at = db.Column(db.DateTime(timezone=True), default=_now)

    run = db.relationship("TestRun", backref=db.backref("attachments", order_by="Attachment.id"))

    @property
    def size_text(self):
        return f"{self.size / 1024:.0f} KB" if self.size < 1024 * 1024 else f"{self.size / 1048576:.1f} MB"

    @property
    def is_image(self):
        return self.content_type.startswith("image/")


# ---------- Member 1 (bonus): AI sprint summaries the PM chose to keep ----------

class SprintSummary(db.Model):
    """An AI-written sprint summary that a PM accepted (kept). Rejected ones are never stored."""

    __tablename__ = "sprint_summary"

    id = db.Column(db.Integer, primary_key=True)
    sprint_id = db.Column(db.ForeignKey("sprint.id"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_by = db.Column(db.String(40), default="")
    created_at = db.Column(db.DateTime(timezone=True), default=_now)

    sprint = db.relationship("Sprint", backref=db.backref(
        "ai_summaries", order_by="SprintSummary.id.desc()", cascade="all, delete-orphan"))
