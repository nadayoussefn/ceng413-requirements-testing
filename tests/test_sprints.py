from datetime import date

from devtrack.db import db
from devtrack.models import Requirement, Sprint


def test_create_sprint(app, make_project):
    project_id = make_project()

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 8),
            end_date=date(2026, 12, 15),
        )
        db.session.add(sprint)
        db.session.commit()

        assert sprint.id is not None
        assert sprint.state == "Planned"
        assert sprint.project.id == project_id


def test_sprint_requirements(
    app, make_project, make_epic, make_requirement
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 8),
            end_date=date(2026, 12, 15),
        )
        requirement = db.session.get(Requirement, requirement_id)

        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()

        assert requirement in sprint.requirements

        sprint.requirements.remove(requirement)
        db.session.commit()

        assert requirement not in sprint.requirements
        assert db.session.get(Requirement, requirement_id) is not None