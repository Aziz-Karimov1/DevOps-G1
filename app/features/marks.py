"""Lecturer mark submission and examination results (Amal)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.db import get_db
from app.features.registration import DEFAULT_SEMESTER

bp = Blueprint("marks", __name__, url_prefix="/marks")
NAV_LABEL = "Marks & Results"
NAV_ENDPOINT = "marks.index"
NAV_ORDER = 3
OWNER = "Amal"
SUMMARY = "Lecturers submit coursework and exam marks; students view results and GPA."

COURSEWORK_WEIGHT = 0.5
EXAM_WEIGHT = 0.5
PASS_MARK = 40
# Prototype grading scale: (minimum total, grade, grade point)
GRADE_SCALE = [
    (80, "A+", 4.0), (75, "A", 3.7), (70, "B+", 3.3), (65, "B", 3.0), (60, "C+", 2.7),
    (55, "C", 2.3), (50, "C-", 2.0), (40, "D", 1.7), (0, "F", 0.0),
]


def parse_mark(raw, label):
    """Convert form input to a float in 0-100. Returns (value, error)."""
    try:
        value = float((raw or "").strip())
    except ValueError:
        return None, f"{label} must be a number."
    if not 0 <= value <= 100:
        return None, f"{label} must be between 0 and 100."
    return round(value, 1), None


def calculate_total(coursework, exam):
    return round(coursework * COURSEWORK_WEIGHT + exam * EXAM_WEIGHT, 1)


def grade_for(total):
    for minimum, grade, point in GRADE_SCALE:
        if total >= minimum:
            return grade, point
    return "F", 0.0


def calculate_gpa(results):
    """Credit-weighted GPA from rows that have `credit_hours` and `total`."""
    credits = sum(r["credit_hours"] for r in results)
    if credits == 0:
        return None
    points = sum(grade_for(r["total"])[1] * r["credit_hours"] for r in results)
    return round(points / credits, 2)


def get_subject_or_404(code):
    row = get_db().execute("SELECT * FROM subjects WHERE code = ?", (code,)).fetchone()
    if row is None:
        abort(404)
    return row


@bp.route("/")
def index():
    db = get_db()
    subjects = db.execute(
        "SELECT s.*, COUNT(m.id) AS marked FROM subjects s LEFT JOIN marks m ON m.subject_code = s.code "
        "GROUP BY s.code ORDER BY s.code").fetchall()
    students = db.execute("SELECT id, student_no, full_name FROM students ORDER BY student_no").fetchall()
    return render_template("marks/index.html", subjects=subjects, students=students)


@bp.route("/subject/<code>", methods=("GET", "POST"))
def submit(code):
    subject = get_subject_or_404(code)
    db = get_db()
    students = db.execute(
        "SELECT s.id, s.student_no, s.full_name FROM students s JOIN enrolments e ON e.student_id = s.id "
        "WHERE e.subject_code = ? AND e.semester = ? ORDER BY s.student_no",
        (subject["code"], DEFAULT_SEMESTER)).fetchall()
    errors = []
    form = {}
    if request.method == "POST":
        form = request.form
        student_id = request.form.get("student_id", type=int)
        lecturer = (request.form.get("lecturer") or "").strip()
        if student_id not in {s["id"] for s in students}:
            errors.append("Select a student registered for this subject.")
        if not 3 <= len(lecturer) <= 100:
            errors.append("Lecturer name is required (3-100 characters).")
        coursework, err = parse_mark(request.form.get("coursework"), "Coursework mark")
        errors += [err] if err else []
        exam, err = parse_mark(request.form.get("exam"), "Exam mark")
        errors += [err] if err else []
        if not errors:
            total = calculate_total(coursework, exam)
            grade, _ = grade_for(total)
            db.execute(
                "INSERT INTO marks (student_id, subject_code, coursework, exam, total, grade, lecturer) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (student_id, subject_code) DO UPDATE SET "
                "coursework = excluded.coursework, exam = excluded.exam, total = excluded.total, "
                "grade = excluded.grade, lecturer = excluded.lecturer, submitted_at = datetime('now')",
                (student_id, code, coursework, exam, total, grade, lecturer))
            db.commit()
            flash(f"Marks saved: total {total}, grade {grade}.", "success")
            return redirect(url_for("marks.submit", code=code))
    submitted = db.execute(
        "SELECT m.*, st.student_no, st.full_name FROM marks m JOIN students st ON st.id = m.student_id "
        "WHERE m.subject_code = ? ORDER BY st.student_no", (code,)).fetchall()
    return render_template("marks/submit.html", subject=subject, students=students, submitted=submitted,
                           errors=errors, form=form, pass_mark=PASS_MARK), (400 if errors else 200)


@bp.route("/results")
def pick_results():
    student_id = request.args.get("student_id", type=int)
    if not student_id:
        flash("Select a student first.", "error")
        return redirect(url_for("marks.index"))
    return redirect(url_for("marks.results", student_id=student_id))


@bp.route("/results/<int:student_id>")
def results(student_id):
    db = get_db()
    student = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if student is None:
        abort(404)
    rows = db.execute(
        "SELECT m.*, s.name AS subject_name, s.credit_hours FROM marks m "
        "JOIN subjects s ON s.code = m.subject_code "
        "WHERE m.student_id = ? ORDER BY s.code", (student_id,)).fetchall()
    return render_template("marks/results.html", student=student, rows=rows, gpa=calculate_gpa(rows),
                           pass_mark=PASS_MARK)
