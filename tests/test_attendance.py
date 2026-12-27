import pytest
from datetime import date

from app.features.attendance import attendance_rate, parse_class_date


def test_attendance_rate_counts_late_as_attended():
    assert attendance_rate(["present", "late", "absent", "present"]) == 75.0
    assert attendance_rate([]) is None


def test_future_and_invalid_dates_rejected():
    today = date(2026, 11, 29)
    assert parse_class_date("2026-11-28", today) == (date(2026, 11, 28), None)
    assert parse_class_date("2026-12-01", today)[1] == "Attendance cannot be recorded for a future date."
    assert parse_class_date("29/11/2026", today)[1].startswith("Class date must be a valid date")


def _sid(query):
    return query("SELECT id FROM students WHERE student_no = 'TP070001'")[0]["id"]  # SE student


def test_take_attendance_and_overwrite_same_day(client, query):
    sid = _sid(query)
    client.post("/attendance/SE301/2026-11-02", data={f"status_{sid}": "absent"})
    res = client.post("/attendance/SE301/2026-11-02", data={f"status_{sid}": "late"}, follow_redirects=True)
    assert b"Attendance saved for 1 student(s)." in res.data
    rows = query("SELECT status FROM attendance WHERE student_id = ?", (sid,))
    assert [r["status"] for r in rows] == ["late"]


def test_report_flags_low_attendance(client, query):
    sid = _sid(query)
    for day, status in (("2026-11-02", "present"), ("2026-11-09", "absent"), ("2026-11-16", "absent")):
        client.post(f"/attendance/SE301/{day}", data={f"status_{sid}": status})
    res = client.get("/attendance/report/SE301")
    assert b"33.3% below minimum" in res.data


def test_invalid_status_and_future_date_rejected(client, query):
    sid = _sid(query)
    res = client.post("/attendance/SE301/2026-11-02", data={f"status_{sid}": "sleeping"},
                      follow_redirects=True)
    assert b"No valid attendance status submitted." in res.data
    assert client.get("/attendance/SE301/2999-01-01").status_code == 400
    assert query("SELECT * FROM attendance") == []


def test_report_counts_students_below_minimum(client, query):
    sid = _sid(query)
    assert b"student(s) below" not in client.get("/attendance/report/SE301").data
    for day in ("2026-11-02", "2026-11-09"):
        client.post(f"/attendance/SE301/{day}", data={f"status_{sid}": "absent"})
    res = client.get("/attendance/report/SE301")
    assert b"1 student(s) below 80%" in res.data


@pytest.fixture(autouse=True)
def student_registered(client, query):
    """Register TP070001 for SE301 before each test."""
    client.post(f"/registration/student/{_sid(query)}/add", data={"subject_code": "SE301"})


def test_only_registered_students_are_listed(client):
    page = client.get("/attendance/SE301/2026-11-02")
    assert b"TP070001" in page.data
    assert b"TP070004" not in page.data
