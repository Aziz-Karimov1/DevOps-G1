import pytest

from app.features.marks import calculate_gpa, calculate_total, grade_for, parse_mark


def test_total_and_grade_boundaries():
    assert calculate_total(80, 70) == 75.0
    assert grade_for(80) == ("A+", 4.0)
    assert grade_for(75) == ("A", 3.7)
    assert grade_for(39.9) == ("F", 0.0)
    assert grade_for(40) == ("D", 1.7)


def test_parse_mark_validation():
    assert parse_mark("85.5", "Exam") == (85.5, None)
    assert parse_mark("abc", "Exam")[1] == "Exam must be a number."
    assert parse_mark("101", "Exam")[1] == "Exam must be between 0 and 100."


def test_gpa_is_credit_weighted():
    rows = [{"total": 85, "credit_hours": 4}, {"total": 66, "credit_hours": 2}]
    assert calculate_gpa(rows) == round((4.0 * 4 + 3.0 * 2) / 6, 2)
    assert calculate_gpa([]) is None


def _sid(query):
    return query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]  # SE student


def test_submit_marks_and_view_results(client, query):
    sid = _sid(query)
    res = client.post("/marks/subject/SE301", data={"student_id": sid, "coursework": "80", "exam": "70",
                                                    "lecturer": "Mr. Lee"}, follow_redirects=True)
    assert b"Marks saved: total 75.0, grade A." in res.data
    results = client.get(f"/marks/results/{sid}")
    assert b"SE301" in results.data and b"3.70" in results.data


def test_resubmission_updates_instead_of_duplicating(client, query):
    sid = _sid(query)
    for exam in ("30", "90"):
        client.post("/marks/subject/SE301", data={"student_id": sid, "coursework": "60", "exam": exam,
                                                  "lecturer": "Mr. Lee"})
    rows = query("SELECT total FROM marks WHERE student_id = ?", (sid,))
    assert len(rows) == 1 and rows[0]["total"] == 75.0


def test_invalid_marks_rejected(client, query):
    sid = _sid(query)
    res = client.post("/marks/subject/SE301", data={"student_id": sid, "coursework": "120", "exam": "x",
                                                    "lecturer": ""})
    assert res.status_code == 400
    assert query("SELECT * FROM marks") == []


def test_student_from_other_programme_rejected(client, query):
    cs_student = query("SELECT id FROM students WHERE student_no = 'TP070002'")[0]["id"]
    form = {"student_id": cs_student, "coursework": "50", "exam": "50", "lecturer": "Mr. Lee"}
    res = client.post("/marks/subject/SE301", data=form)
    assert res.status_code == 400


@pytest.fixture(autouse=True)
def student_registered(client, query):
    """Register TP070001 for SE301 before each test."""
    client.post(f"/registration/student/{_sid(query)}/add", data={"subject_code": "SE301"})


def test_unregistered_student_rejected(client, query):
    other = query("SELECT id FROM students WHERE student_no = 'TP070004'")[0]["id"]
    form = {"student_id": other, "coursework": "50", "exam": "50", "lecturer": "Mr. Lee"}
    res = client.post("/marks/subject/SE301", data=form)
    assert b"Select a student registered for this subject." in res.data
    assert query("SELECT * FROM marks") == []
