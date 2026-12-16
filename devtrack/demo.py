"""Member 1: ready-made demo accounts, one per role, in a "Demo project" (for the class demo).

Runs when the app starts, only if the environment variable DEMO_PASSWORD is set (a VibeHub
secret). The password is never in the code. Safe to run on every start: it only adds what is
missing, and it sets the password again so changing the secret changes the demo password.

    manager  -> Manager / PM (also PM of older projects that have no members)
    analyst  -> Business analyst
    tester   -> QA analyst
"""
import os

from werkzeug.security import generate_password_hash

from .db import db
from .models import Project, ProjectMember, User

DEMO_PROJECT = "Demo project"
DEMO_ACCOUNTS = (("manager", "PM"), ("analyst", "BA"), ("tester", "QA"))
MIN_DEMO_PASSWORD = 8


def demo_password():
    """The demo password from the environment, or "" when demo accounts are off."""
    password = os.environ.get("DEMO_PASSWORD", "")
    return password if len(password) >= MIN_DEMO_PASSWORD else ""


def seed_demo_accounts():
    """Create or update the demo accounts and their roles. Returns True if demo mode is on."""
    password = demo_password()
    if not password:
        return False
    project = db.session.query(Project).filter_by(name=DEMO_PROJECT).first()
    if project is None:
        project = Project(name=DEMO_PROJECT,
                          description="Log in as manager, analyst or tester to try each role.")
        db.session.add(project)
    for username, role in DEMO_ACCOUNTS:
        user = db.session.query(User).filter_by(username=username).first()
        if user is None:
            user = User(username=username)
            db.session.add(user)
        user.password_hash = generate_password_hash(password)
        user.failed_logins = 0
        user.locked_until = None
        member = None
        if project.id is not None and user.id is not None:
            member = db.session.query(ProjectMember).filter_by(project_id=project.id,
                                                               user_id=user.id).first()
        if member is None:
            db.session.add(ProjectMember(project=project, user=user, role=role))
        else:
            member.role = role
    db.session.flush()
    # Projects made before login existed have no members: the manager becomes their PM.
    manager = db.session.query(User).filter_by(username="manager").one()
    for orphan in db.session.query(Project).filter(~Project.members.any()).all():
        db.session.add(ProjectMember(project=orphan, user=manager, role="PM"))
    db.session.commit()
    return True
