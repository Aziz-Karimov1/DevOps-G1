import pytest

from app import create_app
from app.auth import DEFAULT_DEMO_PASSWORD, MAX_ATTEMPTS
from app.db import get_db

ADMIN = {"username": "admin", "password": DEFAULT_DEMO_PASSWORD}


@pytest.fixture
def sid(query):
    return lambda number: query("SELECT id FROM students WHERE student_no = ?", (number,))[0]["id"]


@pytest.mark.parametrize("path", ["/", "/students/", "/marks/", "/registration/", "/attendance/", "/students/1"])
def test_every_page_needs_a_login(anonymous, path):
    res = anonymous.get(path)
    assert res.status_code == 302
    assert res.headers["Location"].startswith("/login")


def test_changes_need_a_login(anonymous, query):
    anonymous.post("/marks/subject/SE301", data={"student_id": 1, "coursework": 90, "exam": 90, "lecturer": "Me Me"})
    assert query("SELECT * FROM marks") == []


def test_login_and_logout(anonymous):
    res = anonymous.post("/login", data=ADMIN, follow_redirects=True)
    assert b"Registry Office" in res.data
    anonymous.post("/logout")
    assert anonymous.get("/").status_code == 302


def test_wrong_password_and_unknown_user_look_the_same(anonymous):
    wrong = anonymous.post("/login", data={"username": "admin", "password": "nope"})
    unknown = anonymous.post("/login", data={"username": "nobody", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    message = b"That username and password don&#39;t match."
    assert message in wrong.data and message in unknown.data


def test_locked_after_repeated_failures(anonymous):
    for _ in range(MAX_ATTEMPTS):
        anonymous.post("/login", data={"username": "admin", "password": "nope"})
    assert anonymous.post("/login", data=ADMIN).status_code == 429
    other_address = {"X-Forwarded-For": "203.0.113.9"}
    assert anonymous.post("/login", data=ADMIN, headers=other_address).status_code == 302


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/\\evil.example"])
def test_login_never_redirects_to_another_site(anonymous, target):
    res = anonymous.post("/login", query_string={"next": target}, data=ADMIN)
    assert res.headers["Location"] == "/"


def test_login_returns_to_the_requested_page(anonymous):
    location = anonymous.get("/students/?q=daniel").headers["Location"]
    assert anonymous.post(location, data=ADMIN).headers["Location"] == "/students/?q=daniel"


def test_lecturer_access(login):
    lecturer = login("lecturer")
    for path in ("/", "/students/", "/students/1", "/marks/subject/SE301", "/attendance/"):
        assert lecturer.get(path).status_code == 200
    for path in ("/students/new", "/students/1/edit", "/registration/"):
        assert lecturer.get(path).status_code == 403


def test_student_sees_only_their_own_record(login, sid):
    student, own, other = login("tp070001"), sid("TP070001"), sid("TP070002")
    for path in ("/students/{}", "/marks/results/{}", "/registration/student/{}"):
        assert student.get(path.format(own)).status_code == 200
        assert student.get(path.format(other)).status_code == 403
    for path in ("/marks/subject/SE301", "/attendance/", "/students/new", f"/students/{own}/edit"):
        assert student.get(path).status_code == 403


def test_student_registers_only_themselves(login, sid, query):
    student = login("tp070001")
    student.post(f"/registration/student/{sid('TP070001')}/add", data={"subject_code": "SE301"})
    student.post(f"/registration/student/{sid('TP070004')}/add", data={"subject_code": "SE301"})
    assert [r["student_id"] for r in query("SELECT student_id FROM enrolments")] == [sid("TP070001")]


def test_staff_lists_send_students_to_their_own_page(login, sid):
    student, own = login("tp070001"), sid("TP070001")
    assert student.get("/students/").headers["Location"] == f"/students/{own}"
    assert student.get("/marks/").headers["Location"] == f"/marks/results/{own}"
    assert student.get("/registration/").headers["Location"] == f"/registration/student/{own}"


def test_access_lists_name_real_pages(app):
    """A typo in the lists would silently lock a page, so every listed endpoint must exist."""
    from app.auth import ANY_ROLE, LECTURER, PUBLIC, STUDENT_OWN, STUDENT_REDIRECT
    known = {rule.endpoint for rule in app.url_map.iter_rules()}
    assert PUBLIC | ANY_ROLE | LECTURER | STUDENT_OWN | set(STUDENT_REDIRECT) <= known


def test_new_student_can_sign_in_with_the_temporary_password(client, login):
    form = {"student_no": "TP071940", "full_name": "New Student", "email": "new@mail.abc.edu.my",
            "date_of_birth": "2004-05-10", "course_code": "SE"}
    page = client.post("/students/new", data=form, follow_redirects=True).get_data(as_text=True)
    temporary = page.split("temporary password ")[1].split(". It is shown")[0]
    assert b"Hello, New" in login("tp071940", temporary).get("/").data


def test_change_password_signs_out_other_sessions(login):
    first, second = login("tp070001"), login("tp070001")
    form = {"current_password": DEFAULT_DEMO_PASSWORD, "new_password": "longer-secret", "confirm_password": "other"}
    assert first.post("/account/password", data=form).status_code == 400
    form["confirm_password"] = "longer-secret"
    assert first.post("/account/password", data=form).status_code == 302
    assert first.get("/").status_code == 200
    assert second.get("/").status_code == 302
    assert login("tp070001").get("/").status_code == 302
    assert login("tp070001", "longer-secret").get("/").status_code == 200


def test_passwords_are_hashed(query):
    assert all(DEFAULT_DEMO_PASSWORD not in r["password_hash"] for r in query("SELECT password_hash FROM users"))


def test_sample_activity_is_loaded_once(tmp_path):
    config = {"TESTING": True, "SEED_ACTIVITY": True, "DATABASE": str(tmp_path / "demo.sqlite"),
              "PASSWORD_HASH_METHOD": "pbkdf2:sha256:1000", "SECRET_KEY": "test"}
    counts = []
    for _ in range(2):
        with create_app(config).app_context():
            counts.append([get_db().execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                           for t in ("students", "users", "enrolments", "attendance", "marks")])
    assert counts[0] == counts[1]
    assert counts[0][:2] == [24, 26] and min(counts[0]) > 0
