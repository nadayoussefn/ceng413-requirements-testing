# DevTrack - CENG413 Term Project

A project management platform for requirements, sprints, and software testing.

[Open the DevTrack demo on VibeHub](https://ceng-413-220212340.okan-uni.atptech.services)

The demo is open without a login so students and instructors can try DevTrack during the class presentation.

## Project Overview

DevTrack is a web-based software project management and testing platform developed for the CENG413 Software Quality Standards course.

The application enables teams to manage projects, organize requirements, plan sprints, create test cases, record test execution results, and monitor software quality throughout the development process.

## Main Features

### Project and Requirements Management

- Create, view, edit, and archive projects.
- Create and manage epics.
- Define requirements and acceptance criteria.
- Organize requirements within projects and epics.
- Track requirement test coverage and status.

### Test Case Management

- Create, edit, delete, and copy test cases.
- Link test cases to requirements.
- Create and manage ordered test steps.
- Define expected and actual test results.
- Record Passed, Failed, and Blocked test results.
- View test execution history.
- Automatically calculate test and requirement statuses.

### Sprint Management

- Create sprints with start and end dates.
- Validate sprint dates and required information.
- View sprint lists and sprint details.
- Assign requirements to sprints.
- Remove requirements from sprints.
- Update sprint states.
- Prevent modifications to archived projects.
- View requirement counts by test status on the sprint detail page (FR-21).
- See each requirement as a card in the board column that matches its current test status (FR-22).

The sprint board has six columns.

- Not Covered
- Not Run
- In Progress
- Passed
- Failed
- Blocked

## Team Contributions

| Member | Functional requirements | Contribution |
| --- | --- | --- |
| Member 1 | FR-01 to FR-08 | Project management, epics, requirements, deployment, and quality pipeline |
| Member 2 | FR-09 to FR-13 and FR-18 to FR-20 | Test cases, test steps, requirement linking, test execution, execution history, and status calculation |
| Member 3 | FR-14 to FR-17 and FR-21 to FR-23 | Sprint management, requirement assignment, sprint states, progress counts, the sprint board, and automated sprint testing |

## Technologies Used

- Python
- Flask
- HTML and CSS
- Jinja2
- SQLAlchemy
- SQLite
- PostgreSQL
- Psycopg
- Gunicorn
- Docker
- Git and GitHub
- GitHub Actions
- VibeHub

## Installation and Setup

### Prerequisites

- Python 3.12
- Git
- pip

### 1. Open the project directory

Clone the GitHub repository or download the project, then open the project directory in a terminal.

### 2. Create a virtual environment

```bash
python3 -m venv .venv
```

### 3. Activate the virtual environment

**macOS or Linux**

```bash
source .venv/bin/activate
```

**Windows**

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

### 5. Run the application

```bash
python app.py
```

Open the application in a web browser at:

http://127.0.0.1:8080

To use port 5001 on macOS or Linux, run the following command.

```bash
PORT=5001 python app.py
```

## Database Configuration

DevTrack uses SQLite by default for local development.

The local database is initialized automatically when the application starts.

For production deployment, PostgreSQL is configured through the `DATABASE_URL` environment variable.

The `SECRET_KEY` environment variable is used for Flask session security and should be configured securely in production.

Sensitive credentials must not be committed to the GitHub repository.

## Automated Testing

### Run the complete automated test suite

```bash
python -m pytest -q
```

### Run the sprint management tests

```bash
python -m pytest tests/test_sprints.py -v
```

### Run tests with a coverage report

```bash
python -m pytest --cov=devtrack --cov-report=term-missing -q
```

## Testing Results

### Sprint Progress and Board Updates

On December 16, 2026, all 75 tests passed locally on the `feature/sprint-improvements` branch, including 22 sprint tests.

Statement coverage reached 100%, with all 625 statements covered.

The additional automated tests verify that an empty sprint displays zero progress counts and that changing a test result updates both the progress summary and the requirement card's position on the sprint board.

### Earlier Local Results

The following results were recorded during local testing on December 14, 2026, on the `feature/sprints` branch.

| Metric | Result |
| --- | --- |
| Total automated tests | 73 |
| Passed tests | 73 |
| Failed tests | 0 |
| Sprint automated tests | 20 |
| Statement coverage | 100% |
| Statements covered | 622 out of 622 |
| Ruff checks | Passed |

All six sprint board requirement test statuses were verified through automated testing.

Manual browser testing was also performed using simulated test execution scenarios to verify status updates and integration between requirements, test cases, and sprints.

Although 100% statement coverage was achieved, this does not guarantee that the application is completely free of defects.

### Testing Evidence

![Automated test and coverage results](screenshots/coverage-results.png)

## Software Quality Pipeline

The project includes a quality pipeline to evaluate software quality, security, testing, and Dockerfile configuration.

| Stage | Tool or Check |
| --- | --- |
| Lint | Ruff |
| Test | Pytest and Pytest-Cov |
| SAST | Bandit |
| Secrets | Detect-Secrets |
| Dependencies | Pip-Audit |
| Docker | Dockerfile configuration checks |

### Run the complete quality pipeline on macOS or Linux

```bash
bash pipeline.sh
```

### Run an individual pipeline stage

```bash
bash pipeline.sh test
```

The quality gate passes when all requested pipeline stages complete successfully.

### Quality Pipeline Results (73-test run)

All six local quality pipeline stages passed successfully, with 73 automated tests passing, 100% statement coverage, and no known dependency vulnerabilities reported by Pip-Audit.

![Quality pipeline results](screenshots/quality-gate-results.png)

## Deployment on VibeHub

DevTrack is deployed on VibeHub using a Docker container. Gunicorn serves the Flask application in production, and the container runs as a non-root user.

- The application connects to a linked PostgreSQL database through the `DATABASE_URL` environment variable.
- Flask's `SECRET_KEY` is stored securely as a VibeHub secret.
- The `/healthz` endpoint is used for liveness checks.
- The `/readyz` endpoint is used for readiness checks.
- CPU and memory limits are configured for the application container.

The deployed application is intended for classroom demonstrations. Login functionality has intentionally been omitted to allow direct access during the presentation.

## Project Structure

```text
ceng413-requirements-testing/
├── .github/
├── devtrack/
│   ├── static/
│   ├── templates/
│   ├── __init__.py
│   ├── db.py
│   ├── health.py
│   ├── models.py
│   ├── plans.py
│   ├── schema.py
│   ├── sprints.py
│   └── testing.py
├── screenshots/
├── tests/
├── AI_LOG.md
├── app.py
├── Dockerfile
├── pipeline.sh
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## AI Usage

AI tools were used to assist with development, debugging, testing, and documentation.

Team members are responsible for reviewing, understanding, and verifying AI-assisted work.

Details of AI usage, corrections, and verification are documented in the [AI Use Log](AI_LOG.md).

## Course Information

- Course: CENG413 - Software Quality Standards
- Project: DevTrack
- Project Type: Team Term Project
