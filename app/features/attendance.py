"""Attendance records (Raghd)."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.db import get_db
from app.features.registration import DEFAULT_SEMESTER

bp = Blueprint("attendance", __name__, url_prefix="/attendance")
NAV_LABEL = "Attendance"
NAV_ENDPOINT = "attendance.index"
NAV_ORDER = 4
OWNER = "Raghd"
SUMMARY = "Take class attendance and track each student's attendance rate."

STATUSES = ("present", "late", "absent")
MIN_ATTENDANCE_PCT = 80


def parse_class_date(raw, today=None):
    """Return (date, error). Class dates must be real dates and not in the future."""
    today = today or date.today()
    try:
        value = date.fromisoformat((raw or "").strip())
    except ValueError:
        return None, "Class date must be a valid date (YYYY-MM-DD)."
    if value > today:
        return None, "Attendance cannot be recorded for a future date."
    return value, None


def attendance_rate(statuses):
    """Percentage of classes attended. Late counts as attended. None when there are no records."""
    statuses = list(statuses)
    if not statuses:
        return None
    attended = sum(1 for s in statuses if s in ("present", "late"))
    return round(100 * attended / len(statuses), 1)


def get_subject_or_404(code):
    row = get_db().execute("SELECT * FROM subjects WHERE code = ?", (code,)).fetchone()
    if row is None:
        abort(404)
    return row


def students_for(subject):
    return get_db().execute(
        "SELECT s.id, s.student_no, s.full_name FROM students s JOIN enrolments e ON e.student_id = s.id "
        "WHERE e.subject_code = ? AND e.semester = ? ORDER BY s.student_no",
        (subject["code"], DEFAULT_SEMESTER)).fetchall()


@bp.route("/")
def index():
    subjects = get_db().execute("SELECT * FROM subjects ORDER BY code").fetchall()
    return render_template("attendance/index.html", subjects=subjects, today=date.today().isoformat())


@bp.route("/take")
def pick():
    code = request.args.get("subject_code", "")
    class_date, error = parse_class_date(request.args.get("class_date"))
    if error or not code:
        flash(error or "Select a subject.", "error")
        return redirect(url_for("attendance.index"))
    return redirect(url_for("attendance.take", code=code, class_date=class_date.isoformat()))


@bp.route("/<code>/<class_date>", methods=("GET", "POST"))
def take(code, class_date):
    subject = get_subject_or_404(code)
    parsed, error = parse_class_date(class_date)
    if error:
        abort(400, description=error)
    students = students_for(subject)
    db = get_db()
    if request.method == "POST":
        saved = 0
        for s in students:
            status = request.form.get(f"status_{s['id']}")
            if status not in STATUSES:
                continue
            db.execute(
                "INSERT INTO attendance (student_id, subject_code, class_date, status) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (student_id, subject_code, class_date) DO UPDATE SET status = excluded.status, "
                "recorded_at = datetime('now')", (s["id"], code, parsed.isoformat(), status))
            saved += 1
        db.commit()
        if saved:
            flash(f"Attendance saved for {saved} student(s).", "success")
        else:
            flash("No valid attendance status submitted.", "error")
        return redirect(url_for("attendance.take", code=code, class_date=parsed.isoformat()))
    existing = {r["student_id"]: r["status"] for r in db.execute(
        "SELECT student_id, status FROM attendance WHERE subject_code = ? AND class_date = ?",
        (code, parsed.isoformat()))}
    return render_template("attendance/take.html", subject=subject, class_date=parsed.isoformat(),
                           students=students, existing=existing, statuses=STATUSES)


@bp.route("/report/<code>")
def report(code):
    subject = get_subject_or_404(code)
    db = get_db()
    rows = []
    for s in students_for(subject):
        statuses = [r["status"] for r in db.execute(
            "SELECT status FROM attendance WHERE student_id = ? AND subject_code = ?", (s["id"], code))]
        rate = attendance_rate(statuses)
        rows.append({"student": s, "classes": len(statuses), "absent": statuses.count("absent"),
                     "late": statuses.count("late"), "rate": rate,
                     "at_risk": rate is not None and rate < MIN_ATTENDANCE_PCT})
    at_risk_count = sum(1 for r in rows if r["at_risk"])
    return render_template("attendance/report.html", subject=subject, rows=rows,
                           minimum=MIN_ATTENDANCE_PCT, at_risk_count=at_risk_count)
