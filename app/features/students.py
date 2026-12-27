"""Student registration and profile management (Aziz)."""
import re
import secrets
import sqlite3
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.auth import add_user, hash_password
from app.db import get_db

bp = Blueprint("students", __name__, url_prefix="/students")
NAV_LABEL = "Students"
NAV_ENDPOINT = "students.index"
NAV_ORDER = 1
OWNER = "Aziz"
SUMMARY = "Register students, view and update profiles, search records."

STUDENT_NO_RE = re.compile(r"^TP\d{6}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^(\+?60|0)1\d{8,9}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'@/-]{2,99}$")
INTAKE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MIN_AGE, MAX_AGE = 16, 80
FIELDS = ("student_no", "full_name", "email", "phone", "date_of_birth", "course_code", "intake", "address")


def clean_form(form):
    data = {f: (form.get(f) or "").strip() for f in FIELDS}
    data["student_no"] = data["student_no"].upper()
    data["email"] = data["email"].lower()
    data["phone"] = data["phone"].replace(" ", "").replace("-", "")
    return data


def age_on(dob, today):
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def validate_student(data, course_codes, today=None):
    """Return a list of error messages. An empty list means the data is valid."""
    today = today or date.today()
    errors = []
    if not STUDENT_NO_RE.match(data["student_no"]):
        errors.append("Student ID must be 'TP' followed by 6 digits, e.g. TP071940.")
    if not NAME_RE.match(data["full_name"]):
        errors.append("Full name must be 3-100 characters and contain letters only.")
    if not EMAIL_RE.match(data["email"]):
        errors.append("Enter a valid email address.")
    if data["phone"] and not PHONE_RE.match(data["phone"]):
        errors.append("Phone must be a Malaysian mobile number, e.g. 0123456789.")
    try:
        dob = date.fromisoformat(data["date_of_birth"])
        if not MIN_AGE <= age_on(dob, today) <= MAX_AGE:
            errors.append(f"Student must be between {MIN_AGE} and {MAX_AGE} years old.")
    except ValueError:
        errors.append("Date of birth must be a valid date (YYYY-MM-DD).")
    if data["course_code"] not in course_codes:
        errors.append("Select a valid programme.")
    if data["intake"] and not INTAKE_RE.match(data["intake"]):
        errors.append("Intake must be in YYYY-MM format, e.g. 2024-09.")
    if len(data["address"]) > 200:
        errors.append("Address must be 200 characters or fewer.")
    return errors


def course_options():
    return get_db().execute("SELECT code, name FROM courses ORDER BY name").fetchall()


def get_student_or_404(student_id):
    row = get_db().execute(
        "SELECT s.*, c.name AS course_name FROM students s "
        "JOIN courses c ON c.code = s.course_code WHERE s.id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


def find_duplicates(data, student_id=0):
    """Return one message per clash, ignoring the student being edited."""
    db = get_db()
    errors = []
    if db.execute("SELECT 1 FROM students WHERE student_no = ? AND id != ?",
                  (data["student_no"], student_id)).fetchone():
        errors.append("That Student ID is already registered.")
    if db.execute("SELECT 1 FROM students WHERE email = ? AND id != ?",
                  (data["email"], student_id)).fetchone():
        errors.append("That email is already used by another student.")
    return errors


def duplicate_error(exc):
    """Fallback for two requests saving the same record at once: the UNIQUE constraint still stops it."""
    msg = str(exc)
    if "student_no" in msg:
        return "That Student ID is already registered."
    if "email" in msg:
        return "That email is already used by another student."
    return "Could not save the student record."


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    course = request.args.get("course", "")
    like = f"%{q}%"
    rows = get_db().execute(
        "SELECT s.id, s.student_no, s.full_name, s.email, s.course_code, s.intake, c.name AS course_name "
        "FROM students s JOIN courses c ON c.code = s.course_code "
        "WHERE (s.student_no LIKE ? OR s.full_name LIKE ? OR s.email LIKE ?) AND (? = '' OR s.course_code = ?) "
        "ORDER BY s.student_no", (like, like, like, course, course)).fetchall()
    return render_template("students/list.html", students=rows, q=q, course=course, courses=course_options())


@bp.route("/new", methods=("GET", "POST"))
def create():
    courses = course_options()
    data = dict.fromkeys(FIELDS, "")
    errors = []
    if request.method == "POST":
        data = clean_form(request.form)
        errors = validate_student(data, {c["code"] for c in courses})
        errors += find_duplicates(data)
        if not errors:
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO students (student_no, full_name, email, phone, date_of_birth, course_code, "
                    "intake, address) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    tuple(data[f] for f in FIELDS),
                )
                temporary = secrets.token_urlsafe(9)
                add_user(db, data["student_no"], hash_password(temporary), "student", data["full_name"],
                         cur.lastrowid)
                db.commit()
                flash(f"Student {data['student_no']} registered.", "success")
                flash(f"Login created. Username {data['student_no'].lower()}, temporary password {temporary}. "
                      "It is shown only once, so pass it on now.", "info")
                return redirect(url_for("students.profile", student_id=cur.lastrowid))
            except sqlite3.IntegrityError as exc:
                errors.append(duplicate_error(exc))
    status = 400 if errors else 200
    return render_template("students/form.html", data=data, courses=courses, errors=errors,
                           mode="new"), status


@bp.route("/<int:student_id>")
def profile(student_id):
    from app.dashboard import student_summary  # imported here because dashboard reads the other features
    student = get_student_or_404(student_id)
    return render_template("students/profile.html", s=student, d=student_summary(student_id))


@bp.route("/<int:student_id>/edit", methods=("GET", "POST"))
def edit(student_id):
    student = get_student_or_404(student_id)
    courses = course_options()
    data = {f: student[f] or "" for f in FIELDS}
    errors = []
    if request.method == "POST":
        data = clean_form(request.form)
        data["student_no"] = student["student_no"]  # Student ID cannot be changed after registration
        errors = validate_student(data, {c["code"] for c in courses})
        errors += find_duplicates(data, student_id)
        if not errors:
            db = get_db()
            try:
                db.execute(
                    "UPDATE students SET full_name = ?, email = ?, phone = ?, date_of_birth = ?, "
                    "course_code = ?, "
                    "intake = ?, address = ?, updated_at = datetime('now') WHERE id = ?",
                    (data["full_name"], data["email"], data["phone"], data["date_of_birth"],
                     data["course_code"], data["intake"], data["address"], student_id),
                )
                db.execute("UPDATE users SET full_name = ? WHERE student_id = ?", (data["full_name"], student_id))
                db.commit()
                flash("Profile updated.", "success")
                return redirect(url_for("students.profile", student_id=student_id))
            except sqlite3.IntegrityError as exc:
                errors.append(duplicate_error(exc))
    status = 400 if errors else 200
    return render_template("students/form.html", data=data, courses=courses, errors=errors,
                           mode="edit", student_id=student_id), status
