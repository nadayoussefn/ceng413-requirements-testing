"""Member 1 (bonus, slide 7): log in, sign up, log out, and "every page needs a login".

- Passwords are stored only as a salted hash (werkzeug, scrypt), never as text.
- After 5 wrong passwords an account is locked for 5 minutes. The counter is in the
  database, so it also works when several copies of the app run.
- The login error never says whether the username exists.
- A form posted from another website is refused (Origin check). Together with the
  SameSite=Lax session cookie (set in create_app) this protects against CSRF.
"""
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db
from .demo import DEMO_ACCOUNTS, demo_password
from .models import ROLE_NAMES, Project, ProjectMember, User

bp = Blueprint("auth", __name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")
MIN_PASSWORD = 8
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 5

# Pages anyone can open without logging in.
PUBLIC_ENDPOINTS = {"auth.login", "auth.register", "static",
                    "health.healthz", "health.readyz"}


def _utc(moment):
    """SQLite gives back times without a time zone; they are stored as UTC."""
    return moment.replace(tzinfo=UTC) if moment and moment.tzinfo is None else moment


def _safe_next(target):
    """Only allow going back to a page on this site (no open redirect)."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("plans.project_list")


@bp.before_app_request
def load_user_and_require_login():
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id else None
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != urlsplit(request.host_url).netloc:
            abort(403, description="Forms can only be sent from DevTrack itself.")
    if g.user is None and request.endpoint not in PUBLIC_ENDPOINTS:
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
    return None


@bp.app_context_processor
def demo_accounts():
    """Usernames of the demo accounts for the login page (never the password)."""
    if not demo_password():
        return {"demo_accounts": []}
    return {"demo_accounts": [(name, ROLE_NAMES[role]) for name, role in DEMO_ACCOUNTS]}


def _login(user):
    session.clear()  # new session on login (no session fixation)
    session["user_id"] = user.id


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        errors = []
        if not USERNAME_RE.match(username):
            errors.append("Username must be 3 to 40 letters, numbers, dots, dashes or underscores.")
        if len(password) < MIN_PASSWORD:
            errors.append(f"Password must be at least {MIN_PASSWORD} characters.")
        if password != (request.form.get("confirm") or ""):
            errors.append("The two passwords are not the same.")
        if not errors and db.session.query(User).filter_by(username=username).first():
            errors.append("That username is taken. Try another.")
        if errors:
            return render_template("auth/register.html", errors=errors,
                                   form={"username": username}), 400

        first_user = db.session.query(User).count() == 0
        user = User(username=username, password_hash=generate_password_hash(password))
        db.session.add(user)
        if first_user:
            # Projects made before login existed have no members: the first account becomes their PM.
            for project in db.session.query(Project).filter(~Project.members.any()).all():
                db.session.add(ProjectMember(project=project, user=user, role="PM"))
        db.session.commit()
        _login(user)
        flash(f"Welcome, {user.username}. Your account was created.")
        return redirect(_safe_next(request.args.get("next")))
    return render_template("auth/register.html", errors=[], form={})


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = db.session.query(User).filter_by(username=username).first()
        now = datetime.now(UTC)
        if user and user.locked_until and _utc(user.locked_until) > now:
            return render_template("auth/login.html", form={"username": username}, errors=[
                f"Too many wrong passwords. Try again in {LOCK_MINUTES} minutes."]), 429
        if user is None or not check_password_hash(user.password_hash, password):
            if user is not None:
                user.failed_logins += 1
                if user.failed_logins >= MAX_FAILED_LOGINS:
                    user.failed_logins = 0
                    user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                db.session.commit()
            return render_template("auth/login.html", form={"username": username},
                                   errors=["Wrong username or password."]), 401
        user.failed_logins = 0
        user.locked_until = None
        db.session.commit()
        _login(user)
        return redirect(_safe_next(request.args.get("next")))
    return render_template("auth/login.html", errors=[], form={})


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You are logged out.")
    return redirect(url_for("auth.login"))
