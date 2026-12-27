from app.db import get_db
from app.features.registration import MAX_CREDITS_PER_SEMESTER, check_registration

STUDENT = {"course_code": "SE"}
SE201 = {"code": "SE201", "course_code": "SE", "credit_hours": 4}


def test_rules_allow_valid_subject():
    assert check_registration(STUDENT, SE201, set(), 0) is None


def test_rules_block_wrong_programme_duplicate_and_credit_limit():
    cs101 = {"code": "CS101", "course_code": "CS", "credit_hours": 4}
    assert "not offered" in check_registration(STUDENT, cs101, set(), 0)
    assert "Already registered" in check_registration(STUDENT, SE201, {"SE201"}, 4)
    assert "Credit limit" in check_registration(STUDENT, SE201, set(), MAX_CREDITS_PER_SEMESTER)


def _student_id(query, student_no="TP070001"):
    return query("SELECT id FROM students WHERE student_no = ?", (student_no,))[0]["id"]


def test_register_and_drop_subject(client, query):
    sid = _student_id(query)
    res = client.post(f"/registration/student/{sid}/add?semester=2026-S2", data={"subject_code": "SE301"},
                      follow_redirects=True)
    assert b"Registered for SE301" in res.data
    rows = query("SELECT id FROM enrolments WHERE student_id = ? AND semester = '2026-S2'", (sid,))
    assert len(rows) == 1
    client.post(f"/registration/student/{sid}/drop/{rows[0]['id']}?semester=2026-S2")
    assert query("SELECT * FROM enrolments WHERE student_id = ?", (sid,)) == []


def test_duplicate_registration_blocked(client, query):
    sid = _student_id(query)
    client.post(f"/registration/student/{sid}/add?semester=2026-S2", data={"subject_code": "SE301"})
    res = client.post(f"/registration/student/{sid}/add?semester=2026-S2", data={"subject_code": "SE301"},
                      follow_redirects=True)
    assert b"Already registered" in res.data
    assert len(query("SELECT * FROM enrolments WHERE student_id = ?", (sid,))) == 1


def test_credit_limit_enforced_over_http(app, client, query):
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO subjects VALUES ('SE399', 'Final Year Project', 4, 'SE')")
        db.commit()
    sid = _student_id(query)
    for code in ("SE101", "SE201", "SE301", "SE302"):  # 4 x 4 = 16 credits, the maximum
        client.post(f"/registration/student/{sid}/add?semester=2026-S2", data={"subject_code": code})
    res = client.post(f"/registration/student/{sid}/add?semester=2026-S2", data={"subject_code": "SE399"},
                      follow_redirects=True)
    assert b"Credit limit exceeded" in res.data
    assert len(query("SELECT * FROM enrolments WHERE student_id = ?", (sid,))) == 4


def test_invalid_semester_rejected(client, query):
    sid = _student_id(query)
    assert client.get(f"/registration/student/{sid}?semester=spring").status_code == 400


def test_students_cannot_choose_another_student(client, login, query):
    page = f"/registration/student/{_student_id(query)}"
    assert b"Choose another student" in client.get(page).data
    assert b"Choose another student" not in login("tp070001").get(page).data


def _run(app, sql, params):
    with app.app_context():
        db = get_db()
        db.execute(sql, params)
        db.commit()


def test_student_cannot_drop_after_classes_start(app, client, login, query):
    sid = _student_id(query)
    page = f"/registration/student/{sid}"
    client.post(f"{page}/add", data={"subject_code": "SE301"})
    row = query("SELECT id FROM enrolments WHERE student_id = ?", (sid,))[0]["id"]
    _run(app, "INSERT INTO attendance (student_id, subject_code, class_date, status) "
              "VALUES (?, 'SE301', '2026-12-01', 'present')", (sid,))
    student = login("tp070001")
    assert b"In progress" in student.get(page).data
    res = student.post(f"{page}/drop/{row}", follow_redirects=True)
    assert b"classes have started" in res.data
    assert len(query("SELECT * FROM enrolments WHERE student_id = ?", (sid,))) == 1
    assert b"Dropped SE301" in client.post(f"{page}/drop/{row}", follow_redirects=True).data


def test_nobody_can_drop_a_graded_subject(app, client, login, query):
    sid = _student_id(query)
    page = f"/registration/student/{sid}"
    client.post(f"{page}/add", data={"subject_code": "SE301"})
    row = query("SELECT id FROM enrolments WHERE student_id = ?", (sid,))[0]["id"]
    _run(app, "INSERT INTO marks (student_id, subject_code, coursework, exam, total, grade, lecturer) "
              "VALUES (?, 'SE301', 70, 70, 70, 'B', 'Dr Test')", (sid,))
    for user in (client, login("tp070001")):
        assert b"Graded" in user.get(page).data
        assert b"already has a mark" in user.post(f"{page}/drop/{row}", follow_redirects=True).data
    assert len(query("SELECT * FROM enrolments WHERE student_id = ?", (sid,))) == 1
