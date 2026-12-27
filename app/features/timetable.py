"""Class and timetable management (Aziz).

A class is saved only if it causes no clash. `find_clashes()` holds the rules and never touches the
database, so the tests can call it directly.
"""
from datetime import datetime, timedelta, timezone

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
MALAYSIA = timezone(timedelta(hours=8))  # the server runs in UTC, and Malaysia has no daylight saving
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
            "room_code": request.args.get("use_room") or form.get("room_code", ""),
            "lecturer_id": form.get("lecturer_id", type=int),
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


def lay_out(classes, first=DAY_START, last=DAY_END):
    """Place one row of classes on a timeline. Classes that share time go on separate lanes, so none is squeezed."""
    lane_ends, blocks = [], []
    for c in sorted(classes, key=lambda c: (c["start_min"], c["id"])):
        lane = next((n for n, end in enumerate(lane_ends) if end <= c["start_min"]), len(lane_ends))
        lane_ends[lane:lane + 1] = [c["end_min"]]
        blocks.append({"c": c, "lane": lane, "left": round(100 * (c["start_min"] - first) / (last - first), 3),
                       "width": round(100 * (c["end_min"] - c["start_min"]) / (last - first), 3)})
    return {"blocks": blocks, "lanes": max(len(lane_ends), 1)}


def next_class(classes, weekday, minute):
    """The class running now or the next one to start, going round to next week after Friday."""
    def wait(c):
        ahead = (c["weekday"] - weekday) % 7 * 1440 + c["end_min"] - minute
        return ahead if ahead > 0 else ahead + 7 * 1440
    return min(classes, key=wait, default=None)


def day_label(c, today, minute):
    if c["weekday"] == today and c["end_min"] <= minute:
        return f"Next {DAYS[c['weekday']]}"
    return {0: "Today", 1: "Tomorrow"}.get((c["weekday"] - today) % 7, DAYS[c["weekday"]])


@bp.app_template_filter("clock")
def clock_filter(minutes):
    return clock(minutes)


@bp.route("/")
def index():
    db = get_db()
    now = datetime.now(MALAYSIA)
    today, minute = now.weekday(), now.hour * 60 + now.minute
    is_student = g.user["role"] == "student"
    view = "rooms" if request.args.get("view") == "rooms" and not is_student else "week"
    day = request.args.get("day", today, type=int)
    day = day if day in range(len(DAYS)) else 0
    course, room = request.args.get("course", ""), request.args.get("room", "")
    lecturer = request.args.get("lecturer", 0, type=int)
    rooms = db.execute("SELECT * FROM rooms ORDER BY code").fetchall()
    if is_student:
        classes = db.execute(CLASS_SQL + "JOIN enrolments e ON e.subject_code = c.subject_code "
                             "WHERE e.student_id = ? AND e.semester = ?",
                             (g.user["student_id"], DEFAULT_SEMESTER)).fetchall()
    elif view == "rooms":
        classes = db.execute(CLASS_SQL + "WHERE c.weekday = ?", (day,)).fetchall()
    else:
        classes = db.execute(CLASS_SQL + "WHERE (? = '' OR s.course_code = ?) AND (? = '' OR c.room_code = ?) "
                             "AND (? = 0 OR c.lecturer_id = ?)",
                             (course, course, room, room, lecturer, lecturer)).fetchall()
    # 08:00 is shown only when something starts then, which leaves more room for every other class
    first, last = min([c["start_min"] // 60 * 60 for c in classes] + [9 * 60]), DAY_END
    if view == "rooms":
        rows = [{"title": r["code"], "note": f"{r['name']}\n{r['capacity']} seats", "weekday": day,
                 "room": r["code"], "is_today": day == today,
                 **lay_out([c for c in classes if c["room_code"] == r["code"]], first, last)} for r in rooms]
    else:
        rows = [{"title": name, "weekday": n, "room": room, "is_today": n == today,
                 **lay_out([c for c in classes if c["weekday"] == n], first, last)} for n, name in enumerate(DAYS)]
    coming = next_class(classes, today, minute) if is_student else None
    return render_template(
        "timetable/index.html", rows=rows, total=len(classes), semester=DEFAULT_SEMESTER, view=view, day=day,
        days=DAYS, hours=range(first, last, 60), first=first, last=last, minute=minute, coming=coming,
        coming_day=day_label(coming, today, minute) if coming else "",
        coming_now=bool(coming) and coming["weekday"] == today and coming["start_min"] <= minute,
        kinds=[k for k in KINDS if any(c["kind"] == k for c in classes)],
        sizes={code: len(ids) for code, ids in registered_students().items()},
        course=course, room=room, lecturer=lecturer, rooms=rooms,
        courses=db.execute("SELECT * FROM courses ORDER BY name").fetchall(),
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
        class_id = db.execute("INSERT INTO classes (subject_code, kind, room_code, lecturer_id, weekday, start_min, "
                              "end_min) VALUES (?, ?, ?, ?, ?, ?, ?)", values).lastrowid
    else:
        db.execute("UPDATE classes SET subject_code = ?, kind = ?, room_code = ?, lecturer_id = ?, weekday = ?, "
                   "start_min = ?, end_min = ? WHERE id = ?", values + (class_id,))
    db.commit()
    flash(f"{data['subject_code']} {data['kind'].lower()} {'updated on' if data['id'] else 'added to'} "
          f"{DAYS[data['weekday']]}, {clock(data['start_min'])} to {clock(data['end_min'])}.", "success")
    return redirect(url_for("timetable.index", _anchor=f"class-{class_id}"))


def get_class_or_404(class_id):
    row = get_db().execute(CLASS_SQL + "WHERE c.id = ?", (class_id,)).fetchone()
    if row is None:
        abort(404)
    return row


@bp.route("/new", methods=("GET", "POST"))
def create():
    if request.method == "POST":
        return save()
    # An empty space on the timetable links here with its day, time and room
    return show_form({"weekday": request.args.get("weekday", 0, type=int), "room_code": request.args.get("room", ""),
                      "start_min": request.args.get("start", 9 * 60, type=int), "duration": 120, "kind": "Lecture"}, [])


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
