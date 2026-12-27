import pytest

from app import create_app
from app.db import get_db
from app.features.timetable import clock, day_label, find_clashes, lay_out, next_class, overlaps

NINE, TEN, ELEVEN = 540, 600, 660
BOOKED = {"id": 1, "subject_code": "SE201", "room_code": "LT1", "lecturer_id": 1, "lecturer": "Mr. Lee",
          "weekday": 0, "start_min": NINE, "end_min": ELEVEN}
FORM = {"subject_code": "SE301", "kind": "Lecture", "room_code": "LT1", "lecturer_id": 1, "weekday": 0,
        "start_min": NINE, "duration": 120}


def wanted(**changes):
    return {**BOOKED, "id": None, "subject_code": "SE301", "room_code": "LT2", "lecturer_id": 2, **changes}


def test_overlap_edges():
    assert overlaps(BOOKED, wanted(start_min=TEN, end_min=720))
    assert overlaps(BOOKED, wanted(start_min=570, end_min=630))  # fully inside
    assert not overlaps(BOOKED, wanted(start_min=ELEVEN, end_min=720))  # back to back
    assert not overlaps(BOOKED, wanted(weekday=1))


def test_each_kind_of_clash_is_reported():
    assert find_clashes(wanted(), [BOOKED], {}) == []
    assert "Room LT1 is already used" in find_clashes(wanted(room_code="LT1"), [BOOKED], {})[0]
    assert "Mr. Lee is already teaching" in find_clashes(wanted(lecturer_id=1), [BOOKED], {})[0]
    students = {"SE201": {1, 2, 3}, "SE301": {2, 3, 4}}
    assert find_clashes(wanted(), [BOOKED], students)[0].startswith("2 registered students would also have SE201")


def test_a_class_never_clashes_with_itself():
    assert find_clashes({**BOOKED, "start_min": TEN}, [BOOKED], {"SE201": {1}}) == []


def test_classes_at_the_same_time_get_their_own_lane():
    row = lay_out([BOOKED, wanted(id=2), wanted(id=3, start_min=ELEVEN, end_min=720)], first=NINE, last=720)
    assert row["lanes"] == 2
    assert [(b["lane"], b["left"], b["width"]) for b in row["blocks"]] == [
        (0, 0, 66.667), (1, 0, 66.667), (0, 66.667, 33.333)]
    assert lay_out([])["lanes"] == 1
    assert clock(NINE) == "09:00"


def test_next_class_looks_ahead_and_wraps_round_the_week():
    monday, friday = BOOKED, wanted(id=2, weekday=4)
    both = [friday, monday]
    assert next_class(both, 0, NINE - 30) is monday
    assert next_class(both, 0, TEN) is monday  # still running
    assert next_class(both, 0, ELEVEN) is friday  # just finished
    assert next_class(both, 6, NINE) is monday  # Sunday
    assert next_class([monday], 0, ELEVEN) is monday  # same class next week
    assert next_class([], 0, NINE) is None
    assert [day_label(monday, 0, NINE), day_label(monday, 0, ELEVEN), day_label(monday, 6, NINE),
            day_label(friday, 0, NINE)] == ["Today", "Next Monday", "Tomorrow", "Friday"]


def test_early_classes_extend_the_day(client):
    client.post("/timetable/new", data=FORM)
    assert b"start=480" not in client.get("/timetable/").data
    client.post("/timetable/new", data={**FORM, "start_min": 480, "duration": 60})
    assert b"start=480" in client.get("/timetable/").data


def test_add_class_then_block_the_clash(client, query):
    page = client.post("/timetable/new", data=FORM, follow_redirects=True)
    assert b"SE301 lecture added to Monday, 09:00 to 11:00." in page.data
    res = client.post("/timetable/new", data={**FORM, "subject_code": "CS101", "start_min": TEN})
    assert res.status_code == 400
    assert b"Room LT1 is already used by SE301" in res.data
    assert b"Mr. Lee Kim Seng is already teaching SE301" in res.data
    assert b"Free rooms at this time" in res.data and b"Use LT2 (80 seats)" in res.data
    assert len(query("SELECT * FROM classes")) == 1


def test_a_suggested_room_saves_in_one_click(client, query):
    client.post("/timetable/new", data=FORM)
    client.post("/timetable/new?use_room=LT2", data={**FORM, "subject_code": "CS101", "lecturer_id": 2})
    assert [r["room_code"] for r in query("SELECT room_code FROM classes ORDER BY id")] == ["LT1", "LT2"]


def test_rooms_view_shows_every_room_for_one_day(client, login):
    client.post("/timetable/new", data=FORM)
    monday = client.get("/timetable/?view=rooms&day=0").data
    assert b"SE301" in monday and monday.count(b"Free all day") == 5
    assert client.get("/timetable/?view=rooms&day=1").data.count(b"Free all day") == 6
    assert client.get("/timetable/?view=rooms&day=9").status_code == 200
    assert b"seats" not in login("tp070001").get("/timetable/?view=rooms").data  # students get their own week


def test_empty_space_opens_the_form_filled_in(client, login):
    assert b"/timetable/new?weekday=1&amp;start=600&amp;room=LT2" in client.get("/timetable/?view=rooms&day=1").data
    page = client.get("/timetable/new?weekday=1&start=600&room=LT2").data
    assert b'value="600" selected' in page and b'value="LT2" selected' in page
    assert b"/timetable/new" not in login("lecturer").get("/timetable/").data


def test_student_sees_the_next_class_first(client, login, query):
    sid = query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]
    client.post(f"/registration/student/{sid}/add", data={"subject_code": "SE301"})
    client.post("/timetable/new", data=FORM)
    page = login("tp070001").get("/timetable/").data
    assert b'aria-label="Next class"' in page and b"Lecture Theatre 1" in page


def test_student_clash_uses_real_registrations(client, query):
    sid = query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]
    for code in ("SE201", "SE301"):
        client.post(f"/registration/student/{sid}/add", data={"subject_code": code})
    client.post("/timetable/new", data=FORM)
    other = {**FORM, "subject_code": "SE201", "room_code": "LT2", "lecturer_id": 2}
    res = client.post("/timetable/new", data=other)
    assert b"1 registered student would also have SE301" in res.data
    assert client.post("/timetable/new", data={**other, "start_min": ELEVEN}).status_code == 302


def test_room_must_be_big_enough(app, client):
    with app.app_context():
        db = get_db()
        db.execute("UPDATE rooms SET capacity = 1 WHERE code = 'M01'")
        for s in db.execute("SELECT id FROM students WHERE course_code = 'SE'").fetchall():
            db.execute("INSERT INTO enrolments (student_id, subject_code, semester) VALUES (?, 'SE301', '2026-S2')",
                       (s["id"],))
        db.commit()
    res = client.post("/timetable/new", data={**FORM, "room_code": "M01"})
    assert b"Meeting Room seats 1, but 2 students are registered for SE301." in res.data


@pytest.mark.parametrize("change", [{"weekday": 6}, {"start_min": 545}, {"duration": 45}, {"room_code": "X"},
                                    {"lecturer_id": 99}, {"kind": "Party"}, {"start_min": 1020, "duration": 120}])
def test_invalid_values_rejected(client, query, change):
    assert client.post("/timetable/new", data={**FORM, **change}).status_code == 400
    assert query("SELECT * FROM classes") == []


def test_edit_and_delete(client, query):
    client.post("/timetable/new", data=FORM)
    class_id = query("SELECT id FROM classes")[0]["id"]
    client.post(f"/timetable/{class_id}/edit", data={**FORM, "start_min": TEN})
    assert query("SELECT start_min FROM classes")[0]["start_min"] == TEN
    client.post(f"/timetable/{class_id}/delete")
    assert query("SELECT * FROM classes") == []
    assert client.get(f"/timetable/{class_id}/edit").status_code == 404


def test_only_admins_change_the_timetable(client, login, query):
    client.post("/timetable/new", data=FORM)
    for username in ("lecturer", "tp070001"):
        user = login(username)
        assert user.get("/timetable/").status_code == 200
        assert user.post("/timetable/new", data={**FORM, "weekday": 2}).status_code == 403
        assert user.post("/timetable/1/delete").status_code == 403
    assert len(query("SELECT * FROM classes")) == 1


def test_students_see_only_their_own_classes(client, login, query):
    client.post("/timetable/new", data=FORM)
    student = login("tp070001")
    assert b"SE301" not in student.get("/timetable/").data
    sid = query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]
    student.post(f"/registration/student/{sid}/add", data={"subject_code": "SE301"})
    assert b"SE301" in student.get("/timetable/").data


def test_sample_timetable_has_no_clashes(tmp_path):
    app = create_app({"TESTING": True, "SEED_ACTIVITY": True, "DATABASE": str(tmp_path / "demo.sqlite"),
                      "PASSWORD_HASH_METHOD": "pbkdf2:sha256:1000", "SECRET_KEY": "test"})
    from app.features.timetable import CLASS_SQL, check_class
    with app.app_context():
        classes = [dict(c) for c in get_db().execute(CLASS_SQL)]
        assert len(classes) == 30
        assert [e for c in classes for e in check_class(c)] == []
