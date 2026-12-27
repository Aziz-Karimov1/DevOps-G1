"""Course and subject registration (Iftiak)."""
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.db import get_db

bp = Blueprint("registration", __name__, url_prefix="/registration")
NAV_LABEL = "Subject Registration"
NAV_ENDPOINT = "registration.index"
NAV_ORDER = 2
OWNER = "Iftiak"
SUMMARY = "Browse courses and register students for subjects each semester."

MAX_CREDITS_PER_SEMESTER = 16
SEMESTER_RE = re.compile(r"^\d{4}-S[1-3]$")
DEFAULT_SEMESTER = "2026-S2"


def check_registration(student, subject, registered_codes, current_credits):
    """Business rules for adding one subject. Returns an error message, or None if allowed."""
    if subject is None:
        return "Subject does not exist."
    if subject["course_code"] != student["course_code"]:
        return f"{subject['code']} is not offered in the student's programme."
    if subject["code"] in registered_codes:
        return f"Already registered for {subject['code']} this semester."
    if current_credits + subject["credit_hours"] > MAX_CREDITS_PER_SEMESTER:
        return f"Credit limit exceeded: maximum {MAX_CREDITS_PER_SEMESTER} credit hours per semester."
    return None


def check_drop(subject, role):
    """Business rules for dropping one subject. Returns an error message, or None if allowed."""
    if subject["graded"]:
        return f"{subject['code']} already has a mark, so it can't be dropped."
    if role == "student" and subject["attended"]:
        return f"{subject['code']} classes have started. Ask an administrator to drop it."
    return None


def get_student_or_404(student_id):
    row = get_db().execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def semester_arg():
    semester = (request.values.get("semester") or DEFAULT_SEMESTER).strip().upper()
    if not SEMESTER_RE.match(semester):
        abort(400, description="Semester must look like 2026-S2.")
    return semester


def registered_subjects(student_id, semester):
    return get_db().execute(
        "SELECT e.id, s.code, s.name, s.credit_hours, e.registered_at, "
        "EXISTS (SELECT 1 FROM marks m WHERE m.student_id = e.student_id "
        "        AND m.subject_code = e.subject_code) AS graded, "
        "EXISTS (SELECT 1 FROM attendance a WHERE a.student_id = e.student_id "
        "        AND a.subject_code = e.subject_code) AS attended "
        "FROM enrolments e "
        "JOIN subjects s ON s.code = e.subject_code "
        "WHERE e.student_id = ? AND e.semester = ? ORDER BY s.code",
        (student_id, semester),
    ).fetchall()


@bp.route("/")
def index():
    db = get_db()
    courses = db.execute("SELECT * FROM courses ORDER BY name").fetchall()
    subjects = db.execute("SELECT * FROM subjects ORDER BY course_code, code").fetchall()
    students = db.execute("SELECT id, student_no, full_name FROM students ORDER BY student_no").fetchall()
    return render_template("registration/index.html", courses=courses, subjects=subjects,
                           students=students, default_semester=DEFAULT_SEMESTER)


@bp.route("/student", methods=("GET",))
def pick_student():
    student_id = request.args.get("student_id", type=int)
    if not student_id:
        flash("Select a student first.", "error")
        return redirect(url_for("registration.index"))
    return redirect(url_for("registration.manage", student_id=student_id, semester=semester_arg()))


@bp.route("/student/<int:student_id>")
def manage(student_id):
    student = get_student_or_404(student_id)
    semester = semester_arg()
    registered = registered_subjects(student_id, semester)
    registered_codes = {r["code"] for r in registered}
    available = get_db().execute(
        "SELECT * FROM subjects WHERE course_code = ? ORDER BY code", (student["course_code"],)
    ).fetchall()
    total = sum(r["credit_hours"] for r in registered)
    return render_template("registration/manage.html", student=student, semester=semester,
                           registered=registered,
                           locked={r["id"] for r in registered if check_drop(r, g.user["role"])},
                           available=[s for s in available if s["code"] not in registered_codes],
                           total=total, max_credits=MAX_CREDITS_PER_SEMESTER)


@bp.route("/student/<int:student_id>/add", methods=("POST",))
def add(student_id):
    student = get_student_or_404(student_id)
    semester = semester_arg()
    db = get_db()
    code = request.form.get("subject_code", "")
    subject = db.execute("SELECT * FROM subjects WHERE code = ?", (code,)).fetchone()
    registered = registered_subjects(student_id, semester)
    error = check_registration(student, subject, {r["code"] for r in registered},
                               sum(r["credit_hours"] for r in registered))
    if error:
        flash(error, "error")
    else:
        db.execute("INSERT INTO enrolments (student_id, subject_code, semester) VALUES (?, ?, ?)",
                   (student_id, subject["code"], semester))
        db.commit()
        flash(f"Registered for {subject['code']} {subject['name']}.", "success")
    return redirect(url_for("registration.manage", student_id=student_id, semester=semester))


@bp.route("/student/<int:student_id>/drop/<int:enrolment_id>", methods=("POST",))
def drop(student_id, enrolment_id):
    semester = semester_arg()
    subject = next((r for r in registered_subjects(student_id, semester) if r["id"] == enrolment_id), None)
    error = check_drop(subject, g.user["role"]) if subject else "Registration not found."
    if error:
        flash(error, "error")
    else:
        db = get_db()
        db.execute("DELETE FROM enrolments WHERE id = ?", (enrolment_id,))
        db.commit()
        flash(f"Dropped {subject['code']} {subject['name']}.", "success")
    return redirect(url_for("registration.manage", student_id=student_id, semester=semester))
