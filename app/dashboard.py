"""Figures for the overview page and the student record page."""
from app.db import get_db
from app.features.attendance import MIN_ATTENDANCE_PCT
from app.features.marks import GRADE_SCALE, PASS_MARK, calculate_gpa
from app.features.registration import DEFAULT_SEMESTER, MAX_CREDITS_PER_SEMESTER, registered_subjects

ATTENDED = "SUM(a.status IN ('present', 'late'))"
RATE = f"ROUND(100.0 * {ATTENDED} / COUNT(*), 1)"


def staff_overview():
    db = get_db()

    def one(sql, *params):
        return db.execute(sql, params).fetchone()[0]

    grade_counts = {r["grade"]: r["n"] for r in db.execute("SELECT grade, COUNT(*) AS n FROM marks GROUP BY grade")}
    grades = [{"grade": grade, "count": grade_counts.get(grade, 0), "from": minimum}
              for minimum, grade, _ in GRADE_SCALE]
    subjects = db.execute(f"SELECT s.code, s.name, s.course_code, {RATE} AS rate FROM attendance a "
                          "JOIN subjects s ON s.code = a.subject_code GROUP BY s.code ORDER BY rate, s.code").fetchall()
    programmes = db.execute("SELECT c.code, c.name, COUNT(s.id) AS students FROM courses c "
                            "LEFT JOIN students s ON s.course_code = c.code GROUP BY c.code ORDER BY c.code").fetchall()
    attention = db.execute(
        "SELECT s.id, s.student_no, s.full_name, s.course_code, t.rate, COALESCE(f.failed, 0) AS failed "
        f"FROM students s LEFT JOIN (SELECT a.student_id, {RATE} AS rate FROM attendance a GROUP BY a.student_id) t "
        "ON t.student_id = s.id LEFT JOIN (SELECT student_id, COUNT(*) AS failed FROM marks WHERE total < ? "
        "GROUP BY student_id) f ON f.student_id = s.id WHERE t.rate < ? OR f.failed > 0 "
        "ORDER BY t.rate IS NULL, t.rate, s.student_no", (PASS_MARK, MIN_ATTENDANCE_PCT)).fetchall()
    return {
        "students": one("SELECT COUNT(*) FROM students"),
        "registrations": one("SELECT COUNT(*) FROM enrolments WHERE semester = ?", DEFAULT_SEMESTER),
        "marks": one("SELECT COUNT(*) FROM marks"),
        "attendance": one(f"SELECT {RATE} FROM attendance a"),
        "grades": grades, "most_common": max((g["count"] for g in grades), default=0),
        "subjects": subjects, "programmes": programmes, "attention": attention,
        "semester": DEFAULT_SEMESTER, "minimum": MIN_ATTENDANCE_PCT,
    }


def student_summary(student_id):
    db = get_db()
    student = db.execute("SELECT s.*, c.name AS course_name FROM students s JOIN courses c "
                         "ON c.code = s.course_code WHERE s.id = ?", (student_id,)).fetchone()
    registered = registered_subjects(student_id, DEFAULT_SEMESTER)
    marks = {r["subject_code"]: r for r in db.execute(
        "SELECT m.*, s.credit_hours FROM marks m JOIN subjects s ON s.code = m.subject_code "
        "WHERE m.student_id = ?", (student_id,))}
    rates = {r["subject_code"]: r["rate"] for r in db.execute(
        f"SELECT a.subject_code, {RATE} AS rate FROM attendance a WHERE a.student_id = ? GROUP BY a.subject_code",
        (student_id,))}
    overall = db.execute(f"SELECT {RATE} FROM attendance a WHERE a.student_id = ?", (student_id,)).fetchone()[0]
    return {
        "student": student, "gpa": calculate_gpa(marks.values()), "attendance": overall,
        "credits": sum(r["credit_hours"] for r in registered), "max_credits": MAX_CREDITS_PER_SEMESTER,
        "subjects": [{"code": r["code"], "name": r["name"], "credits": r["credit_hours"],
                      "rate": rates.get(r["code"]), "mark": marks.get(r["code"])} for r in registered],
        "semester": DEFAULT_SEMESTER, "minimum": MIN_ATTENDANCE_PCT, "pass_mark": PASS_MARK,
    }
