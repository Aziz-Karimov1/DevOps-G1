"""Class and timetable management (Aziz).

A class is saved only if it causes no clash. `find_clashes()` holds the rules and never touches the
database, so the tests can call it directly.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.db import get_db
from app.features.registration import DEFAULT_SEMESTER

bp = Blueprint("timetable", __name__, url_prefix="/timetable")
NAV_LABEL = "Timetable"
NAV_ENDPOINT = "timetable.index"
NAV_ORDER = 5
OWNER = "Aziz"
SUMMARY = "Weekly class timetable with room, lecturer and student clash checks."

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
KINDS = ("Lecture", "Tutorial", "Lab")
DAY_START, DAY_END, STEP = 8 * 60, 18 * 60, 30
DURATIONS = (60, 90, 120, 180)
CLASS_SQL = ("SELECT c.*, s.name AS subject_name, s.course_code, r.name AS room_name, r.capacity, "
             "l.full_name AS lecturer FROM classes c JOIN subjects s ON s.code = c.subject_code "
             "JOIN rooms r ON r.code = c.room_code JOIN lecturers l ON l.id = c.lecturer_id ")


def clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def overlaps(a, b):
    """True when two classes share any time. One ending at 10:00 and one starting at 10:00 do not."""
    return (a["weekday"] == b["weekday"] and a["start_min"] < b["end_min"] and b["start_min"] < a["end_min"])


def find_clashes(new, existing, students_by_subject):
    """Return a message for every clash between `new` and the classes already on the timetable.

    `students_by_subject` maps a subject code to the set of student ids registered for it.
    """
    errors = []
    new_students = students_by_subject.get(new["subject_code"], set())
    for other in existing:
        if other["id"] == new.get("id") or not overlaps(new, other):
            continue
        when = f"{other['subject_code']} on {DAYS[other['weekday']]}, {clock(other['start_min'])} to " \
               f"{clock(other['end_min'])}"
        if other["room_code"] == new["room_code"]:
            errors.append(f"Room {other['room_code']} is already used by {when}.")
        if other["lecturer_id"] == new["lecturer_id"]:
            errors.append(f"{other['lecturer']} is already teaching {when}.")
        if other["subject_code"] == new["subject_code"]:
            errors.append(f"This subject already has a class at that time: {when}.")
            continue
        shared = len(new_students & students_by_subject.get(other["subject_code"], set()))
        if shared:
            errors.append(f"{shared} registered {'student' if shared == 1 else 'students'} would also have {when}.")
    return errors


def parse_form(form):
    """Read the form into a class dict. Returns (class, errors)."""
    db = get_db()
    errors = []
    data = {"subject_code": form.get("subject_code", ""), "kind": form.get("kind", ""),
            "room_code": form.get("room_code", ""), "lecturer_id": form.get("lecturer_id", type=int),
            "weekday": form.get("weekday", type=int), "start_min": form.get("start_min", type=int),
            "duration": form.get("duration", type=int), "end_min": None}
    if not db.execute("SELECT 1 FROM subjects WHERE code = ?", (data["subject_code"],)).fetchone():
        errors.append("Select a subject.")
    if data["kind"] not in KINDS:
        errors.append("Select a class type.")
    if not db.execute("SELECT 1 FROM rooms WHERE code = ?", (data["room_code"],)).fetchone():
        errors.append("Select a room.")
    if not db.execute("SELECT 1 FROM lecturers WHERE id = ?", (data["lecturer_id"],)).fetchone():
        errors.append("Select a lecturer.")
    if data["weekday"] not in range(len(DAYS)):
        errors.append("Select a day from Monday to Friday.")
    if data["duration"] not in DURATIONS:
        errors.append("Select how long the class lasts.")
    if data["start_min"] not in range(DAY_START, DAY_END, STEP):
        errors.append("Select a start time.")
    elif data["duration"] in DURATIONS:
        data["end_min"] = data["start_min"] + data["duration"]
        if data["end_min"] > DAY_END:
            errors.append(f"Classes must end by {clock(DAY_END)}.")
    return data, errors


def registered_students():
    students = {}
    for row in get_db().execute("SELECT subject_code, student_id FROM enrolments WHERE semester = ?",
                                (DEFAULT_SEMESTER,)):
        students.setdefault(row["subject_code"], set()).add(row["student_id"])
    return students


def check_class(data):
    """Every reason this class can't be saved: capacity first, then clashes."""
    db = get_db()
    students = registered_students()
    room = db.execute("SELECT * FROM rooms WHERE code = ?", (data["room_code"],)).fetchone()
    size = len(students.get(data["subject_code"], ()))
    errors = []
    if size > room["capacity"]:
        errors.append(f"{room['name']} seats {room['capacity']}, but {size} students are registered for "
                      f"{data['subject_code']}.")
    return errors + find_clashes(data, db.execute(CLASS_SQL).fetchall(), students)


def free_rooms(data):
    """Rooms that are empty at this time and big enough, to suggest when the chosen one doesn't work."""
    db = get_db()
    size = len(registered_students().get(data["subject_code"], ()))
    busy = {c["room_code"] for c in db.execute("SELECT * FROM classes") if c["id"] != data.get("id")
            and overlaps(data, c)}
    return [r for r in db.execute("SELECT * FROM rooms WHERE capacity >= ? ORDER BY capacity", (size,))
            if r["code"] not in busy]


def place(classes):
    """Work out where each class sits on the weekly grid. Classes at the same time go side by side."""
    days = []
    for weekday, name in enumerate(DAYS):
        group, group_end, placed = [], 0, []
        todays = sorted((c for c in classes if c["weekday"] == weekday), key=lambda c: (c["start_min"], c["id"]))
        for item in todays + [None]:
            if item is None or item["start_min"] >= group_end:
                lanes = max((p["lane"] for p in group), default=0) + 1
                for p in group:
                    p["left"], p["width"] = round(100 * p["lane"] / lanes, 3), round(100 / lanes, 3)
                placed += group
                group, group_end = [], 0
                if item is None:
                    break
            taken = {p["lane"] for p in group if p["c"]["end_min"] > item["start_min"]}
            lane = next(n for n in range(len(group) + 1) if n not in taken)
            span = DAY_END - DAY_START
            group.append({"c": item, "lane": lane, "top": round(100 * (item["start_min"] - DAY_START) / span, 3),
                          "height": round(100 * (item["end_min"] - item["start_min"]) / span, 3)})
            group_end = max(group_end, item["end_min"])
        days.append({"name": name, "classes": placed})
    return days


@bp.app_template_filter("clock")
def clock_filter(minutes):
    return clock(minutes)


@bp.route("/")
def index():
    db = get_db()
    course, room = request.args.get("course", ""), request.args.get("room", "")
    lecturer = request.args.get("lecturer", 0, type=int)
    if g.user["role"] == "student":
        classes = db.execute(CLASS_SQL + "JOIN enrolments e ON e.subject_code = c.subject_code "
                             "WHERE e.student_id = ? AND e.semester = ?",
                             (g.user["student_id"], DEFAULT_SEMESTER)).fetchall()
    else:
        classes = db.execute(CLASS_SQL + "WHERE (? = '' OR s.course_code = ?) AND (? = '' OR c.room_code = ?) "
                             "AND (? = 0 OR c.lecturer_id = ?)",
                             (course, course, room, room, lecturer, lecturer)).fetchall()
    return render_template(
        "timetable/index.html", days=place(classes), total=len(classes), semester=DEFAULT_SEMESTER,
        hours=range(DAY_START, DAY_END, 60), course=course, room=room, lecturer=lecturer,
        courses=db.execute("SELECT * FROM courses ORDER BY name").fetchall(),
        rooms=db.execute("SELECT * FROM rooms ORDER BY code").fetchall(),
        lecturers=db.execute("SELECT * FROM lecturers ORDER BY full_name").fetchall())


def show_form(data, errors, suggestions=(), class_id=None):
    db = get_db()
    return render_template(
        "timetable/form.html", data=data, errors=errors, suggestions=suggestions, class_id=class_id,
        subjects=db.execute("SELECT * FROM subjects ORDER BY code").fetchall(),
        rooms=db.execute("SELECT * FROM rooms ORDER BY code").fetchall(),
        lecturers=db.execute("SELECT * FROM lecturers ORDER BY full_name").fetchall(),
        days=DAYS, kinds=KINDS, durations=DURATIONS, starts=range(DAY_START, DAY_END, STEP)), \
        (400 if errors else 200)


def save(class_id=None):
    """Check and save in one locked transaction, so two people can't book the same room at once."""
    db = get_db()
    data, errors = parse_form(request.form)
    data["id"] = class_id
    if errors:
        return show_form(data, errors, class_id=class_id)
    db.execute("BEGIN IMMEDIATE")
    errors = check_class(data)
    if errors:
        suggestions = free_rooms(data)
        db.rollback()
        return show_form(data, errors, suggestions, class_id)
    values = tuple(data[f] for f in ("subject_code", "kind", "room_code", "lecturer_id", "weekday", "start_min",
                                     "end_min"))
    if class_id is None:
        db.execute("INSERT INTO classes (subject_code, kind, room_code, lecturer_id, weekday, start_min, end_min) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?)", values)
    else:
        db.execute("UPDATE classes SET subject_code = ?, kind = ?, room_code = ?, lecturer_id = ?, weekday = ?, "
                   "start_min = ?, end_min = ? WHERE id = ?", values + (class_id,))
    db.commit()
    flash(f"{data['subject_code']} {data['kind'].lower()} {'added to' if class_id is None else 'updated on'} "
          f"{DAYS[data['weekday']]}, {clock(data['start_min'])} to {clock(data['end_min'])}.", "success")
    return redirect(url_for("timetable.index"))


def get_class_or_404(class_id):
    row = get_db().execute(CLASS_SQL + "WHERE c.id = ?", (class_id,)).fetchone()
    if row is None:
        abort(404)
    return row


@bp.route("/new", methods=("GET", "POST"))
def create():
    if request.method == "POST":
        return save()
    return show_form({"weekday": 0, "start_min": 9 * 60, "duration": 120, "kind": "Lecture"}, [])


@bp.route("/<int:class_id>/edit", methods=("GET", "POST"))
def edit(class_id):
    row = get_class_or_404(class_id)
    if request.method == "POST":
        return save(class_id)
    return show_form({**dict(row), "duration": row["end_min"] - row["start_min"]}, [], class_id=class_id)


@bp.route("/<int:class_id>/delete", methods=("POST",))
def delete(class_id):
    row = get_class_or_404(class_id)
    db = get_db()
    db.execute("DELETE FROM classes WHERE id = ?", (class_id,))
    db.commit()
    flash(f"{row['subject_code']} {row['kind'].lower()} removed from {DAYS[row['weekday']]}.", "success")
    return redirect(url_for("timetable.index"))
