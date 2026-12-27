"""Login, sessions and role-based access.

Every request passes through `check_access()`. Pages are closed by default, so a new page stays
admin-only until its endpoint is added to one of the sets below.
"""
import os
import secrets
import time

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_db

bp = Blueprint("auth", __name__)

DEFAULT_DEMO_PASSWORD = "Demo@2026"
MIN_PASSWORD_LENGTH = 8
MAX_ATTEMPTS = 5
LOCK_SECONDS = 300

PUBLIC = {"auth.login", "health", "static"}
ANY_ROLE = {"index", "auth.logout", "auth.password", "timetable.index"}
LECTURER = {
    "students.index", "students.profile",
    "marks.index", "marks.submit", "marks.pick_results", "marks.results",
    "attendance.index", "attendance.pick", "attendance.take", "attendance.report",
}
# Students may open these pages for their own record only.
STUDENT_OWN = {"students.profile", "marks.results",
               "registration.manage", "registration.add", "registration.drop"}
# Staff list pages send a student to their own version of the page.
STUDENT_REDIRECT = {"students.index": "students.profile", "marks.index": "marks.results",
                    "registration.index": "registration.manage"}


def hash_password(password):
    return generate_password_hash(password, method=current_app.config["PASSWORD_HASH_METHOD"])


def demo_password():
    return os.environ.get("DEMO_PASSWORD") or DEFAULT_DEMO_PASSWORD


def add_user(db, username, password_hash, role, full_name, student_id=None):
    db.execute("INSERT OR IGNORE INTO users (username, password_hash, role, full_name, student_id, session_key) "
               "VALUES (?, ?, ?, ?, ?, ?)",
               (username.lower(), password_hash, role, full_name, student_id, secrets.token_hex(16)))


def can_open(user, endpoint):
    """True if this role may open the page at all. Students are then limited to their own record."""
    if user is None:
        return endpoint in PUBLIC
    if user["role"] == "admin" or endpoint in PUBLIC | ANY_ROLE:
        return True
    if user["role"] == "lecturer":
        return endpoint in LECTURER
    return endpoint in STUDENT_OWN or endpoint in STUDENT_REDIRECT


def load_user():
    g.user = None
    if "user_id" in session:
        row = get_db().execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        # The key changes when the password changes, which signs out every other session.
        if row and secrets.compare_digest(row["session_key"], session.get("key", "")):
            g.user = row
        else:
            session.clear()


def check_access():
    if request.endpoint == "static":
        g.user = None
        return None
    load_user()
    if request.endpoint is None or request.endpoint in PUBLIC:
        return None
    if g.user is None:
        target = request.full_path.rstrip("?") if request.method == "GET" else None
        return redirect(url_for("auth.login", next=target if target != "/" else None))
    if not can_open(g.user, request.endpoint):
        abort(403)
    if g.user["role"] == "student":
        own_id = g.user["student_id"]
        if request.endpoint in STUDENT_REDIRECT:
            return redirect(url_for(STUDENT_REDIRECT[request.endpoint], student_id=own_id))
        if request.endpoint in STUDENT_OWN and request.view_args.get("student_id") != own_id:
            abort(403)
    return None


def safe_next(target):
    """Only follow paths on this site, so a crafted link can't send someone elsewhere after login."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("index")


def is_locked(username):
    since = int(time.time()) - LOCK_SECONDS
    row = get_db().execute("SELECT COUNT(*) AS n FROM login_attempts WHERE username = ? AND ip = ? "
                           "AND attempted_at > ?", (username, request.remote_addr or "", since)).fetchone()
    return row["n"] >= MAX_ATTEMPTS


def start_session(user):
    session.clear()
    session["user_id"] = user["id"]
    session["key"] = user["session_key"]


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("index"))
    error, status, username = None, 200, ""
    if request.method == "POST":
        db = get_db()
        username = (request.form.get("username") or "").strip().lower()[:80]
        password = request.form.get("password") or ""
        if is_locked(username):
            error, status = "Too many failed attempts. Wait 5 minutes, then try again.", 429
        else:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            # Unknown usernames still cost one hash check, so response time doesn't reveal which exist.
            stored = user["password_hash"] if user else current_app.config["DUMMY_HASH"]
            if check_password_hash(stored, password) and user:
                db.execute("DELETE FROM login_attempts WHERE username = ? AND ip = ?",
                           (username, request.remote_addr or ""))
                db.commit()
                start_session(user)
                return redirect(safe_next(request.args.get("next")))
            db.execute("INSERT INTO login_attempts (username, ip, attempted_at) VALUES (?, ?, ?)",
                       (username, request.remote_addr or "", int(time.time())))
            db.commit()
            error, status = "That username and password don't match. Check both and try again.", 401
    show_demo = not os.environ.get("DEMO_PASSWORD")
    return render_template("auth/login.html", error=error, username=username,
                           demo_password=DEFAULT_DEMO_PASSWORD if show_demo else None), status


@bp.route("/logout", methods=("POST",))
def logout():
    session.clear()
    flash("You're signed out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/account/password", methods=("GET", "POST"))
def password():
    errors = []
    if request.method == "POST":
        new = request.form.get("new_password") or ""
        if not check_password_hash(g.user["password_hash"], request.form.get("current_password") or ""):
            errors.append("Your current password is wrong.")
        if len(new) < MIN_PASSWORD_LENGTH:
            errors.append(f"The new password needs at least {MIN_PASSWORD_LENGTH} characters.")
        if new != request.form.get("confirm_password"):
            errors.append("The two new passwords don't match.")
        if not errors:
            db = get_db()
            db.execute("UPDATE users SET password_hash = ?, session_key = ? WHERE id = ?",
                       (hash_password(new), secrets.token_hex(16), g.user["id"]))
            db.commit()
            start_session(db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone())
            flash("Password changed. Any other devices were signed out.", "success")
            return redirect(url_for("index"))
    return render_template("auth/password.html", errors=errors, min_length=MIN_PASSWORD_LENGTH), \
        (400 if errors else 200)
