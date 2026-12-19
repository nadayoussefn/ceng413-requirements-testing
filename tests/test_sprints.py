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


def test_sprint_list_page(client, make_project):
    project_id = make_project()

    response = client.get(f"/projects/{project_id}/sprints")

    assert response.status_code == 200
    assert b"No sprints yet." in response.data


def test_sprint_new_form(client, make_project):
    project_id = make_project()

    response = client.get(f"/projects/{project_id}/sprints/new")

    assert response.status_code == 200
    assert b"New sprint" in response.data


def test_create_sprint_route(app, client, make_project):
    project_id = make_project()

    response = client.post(
        f"/projects/{project_id}/sprints/new",
        data={
            "name": "Sprint 1",
            "start_date": "2026-12-13",
            "end_date": "2026-12-27",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Sprint 1" in response.data
    assert b"Planned" in response.data

    with app.app_context():
        sprint = db.session.query(Sprint).filter_by(
            project_id=project_id,
            name="Sprint 1",
        ).one()

        assert sprint.state == "Planned"
        assert sprint.start_date == date(2026, 12, 13)
        assert sprint.end_date == date(2026, 12, 27)


def test_sprint_invalid_dates(app, client, make_project):
    project_id = make_project()

    response = client.post(
        f"/projects/{project_id}/sprints/new",
        data={
            "name": "Invalid sprint",
            "start_date": "2026-12-27",
            "end_date": "2026-12-13",
        },
    )

    assert response.status_code == 400
    assert b"End date cannot be before start date." in response.data

    with app.app_context():
        assert db.session.query(Sprint).filter_by(
            project_id=project_id
        ).count() == 0


def test_sprint_archived_project(app, client, make_project):
    project_id = make_project()

    response = client.post(f"/projects/{project_id}/archive")
    assert response.status_code == 302

    response = client.get(f"/projects/{project_id}/sprints/new")
    assert response.status_code == 409

    response = client.post(
        f"/projects/{project_id}/sprints/new",
        data={
            "name": "Blocked sprint",
            "start_date": "2026-12-13",
            "end_date": "2026-12-27",
        },
    )

    assert response.status_code == 409

    with app.app_context():
        assert db.session.query(Sprint).filter_by(
            project_id=project_id
        ).count() == 0


def test_assign_requirement_to_sprint(
    app, client, make_project, make_epic, make_requirement
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/sprints/{sprint_id}/requirements/{requirement_id}/assign",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Requirement assigned to sprint." in response.data

    with app.app_context():
        sprint = db.session.get(Sprint, sprint_id)
        requirement = db.session.get(Requirement, requirement_id)
        assert requirement in sprint.requirements


def test_remove_requirement_from_sprint(
    app, client, make_project, make_epic, make_requirement
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/sprints/{sprint_id}/requirements/{requirement_id}/remove",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Requirement removed from sprint." in response.data

    with app.app_context():
        sprint = db.session.get(Sprint, sprint_id)
        requirement = db.session.get(Requirement, requirement_id)
        assert requirement is not None
        assert requirement not in sprint.requirements


def test_reject_cross_project_requirement(
    app, client, make_project, make_epic, make_requirement
):
    project_id = make_project(name="Project A")
    other_project_id = make_project(name="Project B")

    epic_id = make_epic(other_project_id)
    requirement_id = make_requirement(epic_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/sprints/{sprint_id}/requirements/{requirement_id}/assign",
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Requirement belongs to another project." in response.data

    with app.app_context():
        sprint = db.session.get(Sprint, sprint_id)
        requirement = db.session.get(Requirement, requirement_id)
        assert requirement is not None
        assert requirement not in sprint.requirements


def test_change_sprint_state(app, client, make_project):
    project_id = make_project()

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    for state in ("Active", "Completed", "Planned"):
        response = client.post(
            f"/sprints/{sprint_id}/state",
            data={"state": state},
            follow_redirects=True,
        )

        assert response.status_code == 200
        assert b"Sprint state updated." in response.data

        with app.app_context():
            sprint = db.session.get(Sprint, sprint_id)
            assert sprint.state == state


def test_invalid_sprint_state(app, client, make_project):
    project_id = make_project()

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/sprints/{sprint_id}/state",
        data={"state": "Invalid"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Invalid sprint state." in response.data

    with app.app_context():
        sprint = db.session.get(Sprint, sprint_id)
        assert sprint.state == "Planned"


def test_change_state_archived_project(app, client, make_project):
    project_id = make_project()

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(f"/projects/{project_id}/archive")
    assert response.status_code == 302

    response = client.post(
        f"/sprints/{sprint_id}/state",
        data={"state": "Active"},
    )

    assert response.status_code == 409

    with app.app_context():
        sprint = db.session.get(Sprint, sprint_id)
        assert sprint.state == "Planned"


def test_sprint_board_not_covered(
    app, client, make_project, make_epic, make_requirement
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"Not Covered" in response.data
    assert b"status-not-covered" in response.data
    _assert_single_sprint_card(response, requirement_id, "Not Covered")


def test_sprint_board_not_run(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)
    test_id = make_test_case(project_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/tests/{test_id}/links",
        data={"requirement_id": requirement_id},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"Not Run" in response.data
    assert b"status-not-run" in response.data


def test_sprint_board_passed(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)
    test_id = make_test_case(project_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/tests/{test_id}/links",
        data={"requirement_id": requirement_id},
    )
    assert response.status_code == 302

    response = client.post(
        f"/tests/{test_id}/run",
        data={"result": "Passed"},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"Passed" in response.data
    assert b"status-passed" in response.data


def test_sprint_board_failed(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)
    test_id = make_test_case(project_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/tests/{test_id}/links",
        data={"requirement_id": requirement_id},
    )
    assert response.status_code == 302

    response = client.post(
        f"/tests/{test_id}/run",
        data={"result": "Failed"},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"Failed" in response.data
    assert b"status-failed" in response.data
    _assert_single_sprint_card(response, requirement_id, "Failed")


def test_sprint_board_blocked(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)
    test_id = make_test_case(project_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/tests/{test_id}/links",
        data={"requirement_id": requirement_id},
    )
    assert response.status_code == 302

    response = client.post(
        f"/tests/{test_id}/run",
        data={"result": "Blocked"},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"Blocked" in response.data
    assert b"status-blocked" in response.data
    _assert_single_sprint_card(response, requirement_id, "Blocked")


def test_sprint_board_in_progress(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)

    first_test_id = make_test_case(project_id, "Test 1")
    second_test_id = make_test_case(project_id, "Test 2")

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Sprint 1",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(Requirement, requirement_id)
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    for test_id in (first_test_id, second_test_id):
        response = client.post(
            f"/tests/{test_id}/links",
            data={"requirement_id": requirement_id},
        )
        assert response.status_code == 302

    response = client.post(
        f"/tests/{first_test_id}/run",
        data={"result": "Passed"},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200
    assert b"In Progress" in response.data
    assert b"status-in-progress" in response.data
    _assert_single_sprint_card(response, requirement_id, "In Progress")


def test_sprint_invalid_date_format(app, client, make_project):
    project_id = make_project()

    response = client.post(
        f"/projects/{project_id}/sprints/new",
        data={
            "name": "Sprint 1",
            "start_date": "invalid-date",
            "end_date": "2026-12-27",
        },
    )

    assert response.status_code == 400
    assert b"Valid start and end dates are required." in response.data

    with app.app_context():
        assert db.session.query(Sprint).filter_by(
            project_id=project_id
        ).count() == 0


def test_sprint_progress_and_board_empty(app, client, make_project):
    project_id = make_project()

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Empty Sprint",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.get(f"/sprints/{sprint_id}")

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    progress = html.split('id="sprint-progress">', 1)[1]
    progress = progress.split("</p>", 1)[0]

    board = html.split('id="sprint-board"', 1)[1]
    board = board.split("</div>", 1)[0]

    statuses = (
        "Not Covered",
        "Not Run",
        "In Progress",
        "Passed",
        "Failed",
        "Blocked",
    )

    for status in statuses:
        assert f"<span>{status}: 0</span>" in progress
        assert f'data-status="{status}"' in board

    assert board.count('class="sprint-board-column"') == 6
    assert board.count("No requirements") == 6
    assert 'class="sprint-board-card"' not in board


def test_sprint_progress_and_board_status_update(
    app, client, make_project, make_epic,
    make_requirement, make_test_case
):
    project_id = make_project()
    epic_id = make_epic(project_id)
    requirement_id = make_requirement(epic_id)
    test_id = make_test_case(project_id)

    with app.app_context():
        sprint = Sprint(
            project_id=project_id,
            name="Progress Sprint",
            start_date=date(2026, 12, 13),
            end_date=date(2026, 12, 27),
        )
        requirement = db.session.get(
            Requirement, requirement_id
        )
        sprint.requirements.append(requirement)
        db.session.add(sprint)
        db.session.commit()
        sprint_id = sprint.id

    response = client.post(
        f"/tests/{test_id}/links",
        data={"requirement_id": requirement_id},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")
    assert response.status_code == 200

    html = response.get_data(as_text=True)
    progress = html.split('id="sprint-progress">', 1)[1]
    progress = progress.split("</p>", 1)[0]

    assert "<span>Not Run: 1</span>" in progress
    assert "<span>Passed: 0</span>" in progress

    column = html.split('data-status="Not Run">', 1)[1]
    column = column.split("</section>", 1)[0]

    assert f'data-requirement-id="{requirement_id}"' in column

    response = client.post(
        f"/tests/{test_id}/run",
        data={"result": "Passed"},
    )
    assert response.status_code == 302

    response = client.get(f"/sprints/{sprint_id}")
    assert response.status_code == 200

    html = response.get_data(as_text=True)
    progress = html.split('id="sprint-progress">', 1)[1]
    progress = progress.split("</p>", 1)[0]

    assert "<span>Not Run: 0</span>" in progress
    assert "<span>Passed: 1</span>" in progress

    passed_column = html.split('data-status="Passed">', 1)[1]
    passed_column = passed_column.split("</section>", 1)[0]

    not_run_column = html.split('data-status="Not Run">', 1)[1]
    not_run_column = not_run_column.split("</section>", 1)[0]

    assert f'data-requirement-id="{requirement_id}"' in passed_column
    assert f'data-requirement-id="{requirement_id}"' not in not_run_column


def _assert_single_sprint_card(response, requirement_id, expected_status):
    html = response.get_data(as_text=True)
    progress = html.split('id="sprint-progress"', 1)[1].split("</p>", 1)[0]
    board = html.split('id="sprint-board"', 1)[1]
    card = f'data-requirement-id="{requirement_id}"'
    statuses = (
        "Not Covered", "Not Run", "In Progress",
        "Passed", "Failed", "Blocked",
    )

    assert expected_status in statuses
    for status in statuses:
        count = 1 if status == expected_status else 0
        assert f"<span>{status}: {count}</span>" in progress

        marker = f'data-status="{status}"'
        assert marker in board
        column = board.split(marker, 1)[1].split("</section>", 1)[0]
        assert column.count(card) == count, status