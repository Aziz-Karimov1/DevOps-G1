import pytest

from app import create_app
from app.db import get_db
from app.features.timetable import clock, find_clashes, overlaps, place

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


def test_classes_at_the_same_time_share_the_column():
    monday = place([BOOKED, wanted(id=2), wanted(id=3, start_min=ELEVEN, end_min=720)])[0]["classes"]
    assert [(p["left"], p["width"]) for p in monday] == [(0, 50), (50, 50), (0, 100)]
    assert clock(NINE) == "09:00"


def test_add_class_then_block_the_clash(client, query):
    page = client.post("/timetable/new", data=FORM, follow_redirects=True)
    assert b"SE301 lecture added to Monday, 09:00 to 11:00." in page.data
    res = client.post("/timetable/new", data={**FORM, "subject_code": "CS101", "start_min": TEN})
    assert res.status_code == 400
    assert b"Room LT1 is already used by SE301" in res.data
    assert b"Mr. Lee Kim Seng is already teaching SE301" in res.data
    assert b"Free rooms at this time" in res.data and b"LT2 (80 seats)" in res.data
    assert len(query("SELECT * FROM classes")) == 1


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
