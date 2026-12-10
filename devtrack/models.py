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


class TestCase(db.Model):
    """Placeholder owned by Member 2: add steps, runs and results here."""

    __tablename__ = "test_case"
    __test__ = False  # tell pytest this is not a test class

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)

    requirements = db.relationship(
        "Requirement", secondary=requirement_test_case, back_populates="test_cases"
    )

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