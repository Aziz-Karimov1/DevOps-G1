from datetime import date

from app.features.students import validate_student

VALID = {
    "student_no": "TP071940", "full_name": "Aziz Karimov", "email": "aziz@mail.abc.edu.my",
    "phone": "0123456789", "date_of_birth": "2004-05-10", "course_code": "SE",
    "intake": "2025-09", "address": "Bukit Jalil",
}
COURSES = {"CS", "SE", "IT"}


def test_valid_student_has_no_errors():
    assert validate_student(dict(VALID), COURSES, today=date(2026, 11, 29)) == []


def test_invalid_fields_are_rejected():
    bad = dict(VALID, student_no="123", email="not-an-email", phone="999", course_code="XX")
    errors = validate_student(bad, COURSES, today=date(2026, 11, 29))
    assert len(errors) == 4


def test_age_limit_enforced():
    too_young = dict(VALID, date_of_birth="2015-01-01")
    assert any("years old" in e for e in validate_student(too_young, COURSES, today=date(2026, 11, 29)))


def test_register_student_and_view_profile(client, query):
    res = client.post("/students/new", data=VALID, follow_redirects=True)
    assert res.status_code == 200
    assert b"Student TP071940 registered." in res.data
    assert b"Aziz Karimov" in res.data
    assert len(query("SELECT * FROM students WHERE student_no = 'TP071940'")) == 1


def test_duplicate_student_id_rejected(client, query):
    client.post("/students/new", data=VALID)
    res = client.post("/students/new", data=dict(VALID, email="other@mail.abc.edu.my"))
    assert res.status_code == 400
    assert b"already registered" in res.data
    assert len(query("SELECT * FROM students WHERE student_no = 'TP071940'")) == 1


def test_edit_profile_updates_record(client, query):
    student_id = query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]
    form = dict(VALID, student_no="TP070001", email="tp070001@mail.abc.edu.my", full_name="Nur Aisyah Ahmad")
    res = client.post(f"/students/{student_id}/edit", data=form, follow_redirects=True)
    assert b"Profile updated." in res.data
    row = query("SELECT full_name FROM students WHERE id = ?", (student_id,))[0]
    assert row["full_name"] == "Nur Aisyah Ahmad"


def test_search_filters_list(client):
    res = client.get("/students/?q=Daniel")
    assert b"TP070002" in res.data
    assert b"TP070001" not in res.data


def test_duplicate_id_and_email_reported_separately(client, query):
    client.post("/students/new", data=VALID)
    res = client.post("/students/new", data=VALID)
    assert res.status_code == 400
    assert b"That Student ID is already registered." in res.data
    assert b"That email is already used by another student." in res.data
    res = client.post("/students/new", data=dict(VALID, student_no="TP071941"))
    assert b"That Student ID is already registered." not in res.data
    assert b"That email is already used by another student." in res.data


def test_edit_cannot_take_another_students_email(client, query):
    student_id = query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]
    res = client.post(f"/students/{student_id}/edit", data=dict(VALID, email="tp070002@mail.abc.edu.my"))
    assert res.status_code == 400
    assert b"That email is already used by another student." in res.data
    row = query("SELECT email FROM students WHERE id = ?", (student_id,))[0]
    assert row["email"] == "tp070001@mail.abc.edu.my"
