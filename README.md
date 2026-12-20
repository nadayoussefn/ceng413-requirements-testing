# DevTrack - CENG413 Term Project

A project management platform for requirements, sprints, and software testing.

## Project Overview

DevTrack is a web-based software project management and testing platform developed for the CENG413 Software Quality Standards course.

The application enables teams to manage projects, organize requirements, plan sprints, create test cases, record test execution results, and monitor software quality throughout the development process.

## Live Site

The app runs on VibeHub: https://ceng-413-220212340.okan-uni.atptech.services

Every page needs a login (only `/healthz` and `/readyz` are public). For the demo there are three
ready-made accounts in the **Demo project**, one per role. Their password is the `DEMO_PASSWORD`
VibeHub secret (ask the team; it is never stored in the code):

| Username | Role |
| --- | --- |
| `manager` | Manager / PM |
| `analyst` | Business analyst |
| `tester` | QA analyst |

Anyone can also create an account with **Sign up**. A new account sees no projects until a PM
adds it to a project on the **Members** page.

## Main Features

### Project and Requirements Management

- Create, view, edit, and archive projects.
- Delete projects, epics, and requirements after a confirmation page that lists what is removed and what stays (PM deletes projects and epics; PM or BA deletes requirements). Linked test cases keep their history; deleting a project also removes its evidence files.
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
- Automatically display requirement test statuses on the sprint board.

The sprint board supports six requirement test statuses:

- Not Covered
- Not Run
- In Progress
- Passed
- Failed
- Blocked

### Sprint Progress and Board (FR-21 to FR-23)

- The sprint page shows how many of its requirements are verified, with a progress bar and a count per status (FR-21).
- The sprint board has one column per requirement status: Not Covered, Not Run, In Progress, Passed, Failed, Blocked (FR-22).
- Statuses are worked out from the latest test runs on every page load, so the board changes as soon as QA saves a result (FR-23).

### Extra Features

- **Login and a role per project (slide 7 bonus):** the creator of a project is its PM; the PM adds Business analysts and QA analysts on the Members page. Only members see a project (404 for others); an action a role may not do returns 403 (for example, a QA analyst editing a requirement). The full permission table is `RULES` in `devtrack/access.py` and is shown on the Members page.
- **Evidence attachments (slide 7 bonus):** PM and QA attach a screenshot or file (PNG, JPEG, GIF, WebP, PDF, TXT, LOG, at most 5 MB, checked by content) to a test run. Files are stored in the RustFS component, so they survive restarts.
- **Project dashboard:** requirement coverage %, test pass rate, requirements by status, pass rate per sprint and the failed tests, as simple charts.
- **Failed test notification (n8n):** when a test run is saved as Failed, DevTrack sends a webhook to n8n, which adds a row to a Google Sheet and emails the team. See `docs/n8n/`.

## Team Contributions

| Member | Contribution |
| --- | --- |
| Member 1 | Project management, epics, requirements, deployment, and quality pipeline |
| Member 2 | Test cases, test steps, requirement linking, test execution, execution history, and status calculation |
| Member 3 | Sprint management, requirement assignment, sprint states, sprint board integration, and automated sprint testing |

## Functional Requirements by Member

| Member | Functional requirements |
| --- | --- |
| Member 1 | FR-01 to FR-08 (projects, epics, requirements), plus login and roles, evidence attachments, dashboard, n8n notification, deployment and pipeline |
| Member 2 | FR-09 to FR-13 (test cases, links, steps, copy, runs), FR-18 to FR-20 (test status, requirement status, history) |
| Member 3 | FR-14 to FR-17 (sprints, add and remove requirements, states), FR-21 to FR-23 (sprint progress, board, live status) |

FR-24 is the number of the project part as a whole (confirmed with the teacher), not a separate feature.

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
- VibeHub (PostgreSQL and RustFS components)
- n8n (workflow automation, Google Sheets and Gmail)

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

On macOS or Linux:

```bash
source .venv/bin/activate
```

On Windows:

```powershell
.venv\Scripts\Activate.ps1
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

Open the application in a web browser:

http://127.0.0.1:8080

To use port 5001 on macOS or Linux:

```bash
PORT=5001 python app.py
```

## Database Configuration

DevTrack uses SQLite by default for local development.

The local database is initialized automatically when the application starts.

For production deployment, PostgreSQL is configured through the DATABASE_URL environment variable.

The SECRET_KEY environment variable can be configured for Flask session security and should be set securely in production.

Sensitive credentials must not be committed to the GitHub repository.

## Automated Testing

Run the complete automated test suite:

```bash
python -m pytest -q
```

Run the sprint management tests:

```bash
python -m pytest tests/test_sprints.py -v
```

Run tests with a coverage report:

```bash
python -m pytest --cov=devtrack --cov-report=term-missing -q
```

## Testing Results

The following results were recorded during local testing on December 14, 2026, on the feature/sprints branch.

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

Latest full run (December 20, 2026, with the delete feature): **152 tests passed, 0 failed,
100% statement coverage (1191 of 1191 statements)**, Ruff, Bandit, detect-secrets and pip-audit
all passed.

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

Run the complete quality pipeline on macOS or Linux:

```bash
bash pipeline.sh
```

Run an individual pipeline stage:

```bash
bash pipeline.sh test
```

The quality gate passes when all requested pipeline stages complete successfully.

### Quality Pipeline Results

All six local quality pipeline stages passed successfully, with 73 automated tests passing, 100% statement coverage, and no known dependency vulnerabilities reported by Pip-Audit.

![Quality pipeline results](screenshots/quality-gate-results.png)

## Deployment

DevTrack is deployed on **VibeHub** as one stateless container (Docker, Gunicorn with 4 threads):

- **Base image:** pinned `python:3.12.12-slim`; the app runs as a non-root user (`appuser`).
  The Dockerfile upgrades OpenSSL, glibc and passwd and fails the build if a fixed version is missing.
- **Data:** the linked **PostgreSQL** component provides `DATABASE_URL`. On VibeHub the app refuses
  to start without it, so data is never written inside the container.
- **Files:** the linked **RustFS** component provides the `RUSTFS_*` keys for evidence files.
- **Secrets (VibeHub, type Secret):** `SECRET_KEY` (sessions), `DEMO_PASSWORD` (demo accounts),
  `N8N_WEBHOOK_URL` and `N8N_WEBHOOK_TOKEN` (notifications). Nothing secret is in the repository.
- **Health:** liveness probe `/healthz` and readiness probe `/readyz` (checks the database), every 10 seconds.
- **Resources:** CPU 10m request / 300m limit, memory 175Mi / 350Mi.
- **Build gate:** every VibeHub build runs a secret scan, SAST, a dependency scan and an image scan;
  a fixable high or critical finding blocks the deploy.

## Project Structure

```text
ceng413-requirements-testing/
├── .github/workflows/ci.yml   # GitHub Actions quality pipeline
├── devtrack/
│   ├── static/ and templates/
│   ├── __init__.py            # app factory, settings, blueprints
│   ├── access.py              # roles per project (403 / 404), members page
│   ├── auth.py                # sign up, log in, log out
│   ├── dashboard.py           # project dashboard
│   ├── db.py, health.py, models.py, schema.py
│   ├── demo.py                # demo accounts from DEMO_PASSWORD
│   ├── evidence.py, storage.py  # evidence attachments in RustFS
│   ├── notify.py              # failed test -> n8n webhook
│   ├── plans.py               # Member 1: projects, epics, requirements
│   ├── sprints.py             # Member 3: sprints, progress, board
│   └── testing.py             # Member 2: test cases, steps, runs
├── docs/n8n/                  # n8n workflow and setup steps
├── screenshots/
├── tests/
├── AI_LOG.md, README.md
├── app.py, Dockerfile, pipeline.sh, pyproject.toml
└── requirements.txt, requirements-dev.txt
```

## AI Usage

AI tools were used to assist with development, debugging, testing, and documentation.

Team members are responsible for reviewing, understanding, and verifying AI-assisted work.

Details of AI usage, corrections, and verification are documented in the [AI Use Log](AI_LOG.md).

## Course Information

- Course: CENG413 - Software Quality Standards
- Project: DevTrack
- Project Type: Team Term Project
