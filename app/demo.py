"""Demo accounts and sample activity.

SQLite lives inside the container, so every deploy starts empty. This fills it again with the same
fictional data, which means the dashboard and every feature have something to show straight away.
"""
import random
from datetime import date, timedelta

from app.auth import add_user, demo_password, hash_password
from app.db import get_db
from app.features.attendance import attendance_rate
from app.features.marks import calculate_total, grade_for
from app.features.registration import DEFAULT_SEMESTER, MAX_CREDITS_PER_SEMESTER
from app.features.timetable import DAY_END, DAY_START, DAYS, check_class

SUBJECTS = [
    ("CS202", "Operating Systems", 4, "CS"), ("CS302", "Computer Graphics", 4, "CS"),
    ("SE303", "Human Computer Interaction", 4, "SE"),
    ("IT202", "Network Security", 4, "IT"), ("IT302", "Systems Administration", 4, "IT"),
]
STUDENTS = [
    ("Farah Nabila Binti Zainal", "SE"), ("Kavin Subramaniam", "CS"), ("Tan Zhi Hao", "IT"),
    ("Siti Khadijah Binti Omar", "CS"), ("Marcus Wong Jun Kit", "SE"), ("Anjali Devi", "IT"),
    ("Amirul Hakim Bin Yusof", "IT"), ("Rachel Goh Pei Shan", "SE"), ("Darren Chong", "CS"),
    ("Nurul Izzah Binti Kamal", "SE"), ("Vikram Pillai", "CS"), ("Lee Xin Yi", "IT"),
    ("Hakeem Bin Roslan", "SE"), ("Sophia Lau", "CS"), ("Thinesh Kumar", "IT"),
    ("Alia Sofea Binti Idris", "SE"), ("Benjamin Teoh", "SE"), ("Yong Mei Qi", "CS"),
]
CITIES = ["Bukit Jalil, Kuala Lumpur", "Puchong, Selangor", "Subang Jaya, Selangor", "Cheras, Kuala Lumpur"]
WEEKS = 7


def seed(with_activity):
    """Safe to run on every start: the write lock stops two gunicorn workers seeding at once."""
    db = get_db()
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    try:
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None:
            if with_activity:
                add_students(db)
            add_accounts(db)
            if with_activity:
                add_activity(db)
                add_classes(db)
        db.commit()
    except Exception:
        db.rollback()
        raise


def add_students(db):
    rng = random.Random(7)
    db.executemany("INSERT OR IGNORE INTO subjects (code, name, credit_hours, course_code) VALUES (?, ?, ?, ?)",
                   SUBJECTS)
    for number, (name, course) in enumerate(STUDENTS, start=7):
        student_no = f"TP0700{number:02d}"
        born = date(2003, 1, 15) + timedelta(days=rng.randrange(900))
        db.execute("INSERT OR IGNORE INTO students (student_no, full_name, email, phone, date_of_birth, "
                   "course_code, intake, address) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (student_no, name, f"{student_no.lower()}@mail.abc.edu.my", f"01{rng.randrange(10**7, 10**8)}",
                    born.isoformat(), course, rng.choice(["2024-09", "2025-01", "2025-09"]), rng.choice(CITIES)))


def add_accounts(db):
    shared = hash_password(demo_password())  # one hash: the demo accounts share one public password
    add_user(db, "admin", shared, "admin", "Registry Office")
    add_user(db, "lecturer", shared, "lecturer", "Mr. Lee Kim Seng")
    for s in db.execute("SELECT id, student_no, full_name FROM students").fetchall():
        add_user(db, s["student_no"], shared, "student", s["full_name"], s["id"])


def add_activity(db):
    rng = random.Random(2026)
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    for s in db.execute("SELECT id, student_no, course_code FROM students ORDER BY id").fetchall():
        effort = rng.triangular(0.35, 1, 0.85)
        credits = 0
        subjects = db.execute("SELECT code, credit_hours FROM subjects WHERE course_code = ? ORDER BY code",
                              (s["course_code"],)).fetchall()
        chosen = rng.sample(subjects, rng.choice([3, 3, 4]))
        if s["student_no"] == "TP070001":
            chosen = chosen[:3]  # the demo student keeps room to register one more subject
        for index, subject in enumerate(chosen):
            credits += subject["credit_hours"]
            if credits > MAX_CREDITS_PER_SEMESTER:
                break
            db.execute("INSERT OR IGNORE INTO enrolments (student_id, subject_code, semester) VALUES (?, ?, ?)",
                       (s["id"], subject["code"], DEFAULT_SEMESTER))
            statuses = []
            for week in range(1, WEEKS + 1):
                roll = rng.random()
                status = "present" if roll < 0.55 + 0.42 * effort else rng.choice(["late", "absent", "absent"])
                statuses.append(status)
                db.execute("INSERT OR IGNORE INTO attendance (student_id, subject_code, class_date, status) "
                           "VALUES (?, ?, ?, ?)",
                           (s["id"], subject["code"], (monday - timedelta(weeks=week)).isoformat(), status))
            if index < 2:  # leave some subjects unmarked, as they would be mid-semester
                base = 70 * effort + 0.14 * attendance_rate(statuses)
                coursework, exam = (round(min(98, max(12, rng.gauss(base, 11)))) for _ in range(2))
                total = calculate_total(coursework, exam)
                db.execute("INSERT OR IGNORE INTO marks (student_id, subject_code, coursework, exam, total, grade, "
                           "lecturer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (s["id"], subject["code"], coursework, exam, total, grade_for(total)[0],
                            "Mr. Lee Kim Seng"))


def add_classes(db):
    """Give every subject a lecture and a tutorial, using the same clash check as the real form."""
    rng = random.Random(11)
    lecturers = [r["id"] for r in db.execute("SELECT id FROM lecturers ORDER BY id")]
    subjects = [r["code"] for r in db.execute("SELECT code FROM subjects ORDER BY code")]
    slots = [(day, start) for day in range(len(DAYS)) for start in range(DAY_START + 60, DAY_END - 60, 60)]
    for number, subject in enumerate(subjects):
        for kind, length, rooms in (("Lecture", 120, ["LT1", "LT2"]), ("Tutorial", 60, ["R201", "R202", "LAB1"])):
            rng.shuffle(slots)
            for day, start in slots:
                new = {"subject_code": subject, "kind": kind, "room_code": rng.choice(rooms),
                       "lecturer_id": lecturers[number % len(lecturers)], "weekday": day, "start_min": start,
                       "end_min": start + length}
                if new["end_min"] <= DAY_END and not check_class(new):
                    db.execute("INSERT INTO classes (subject_code, kind, room_code, lecturer_id, weekday, start_min, "
                               "end_min) VALUES (:subject_code, :kind, :room_code, :lecturer_id, :weekday, "
                               ":start_min, :end_min)", new)
                    break
