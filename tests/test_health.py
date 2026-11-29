def test_health_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_home_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Student Management System" in res.data


def test_core_seed_data_loaded(query):
    assert len(query("SELECT * FROM courses")) == 3
    assert len(query("SELECT * FROM subjects")) == 10
    assert len(query("SELECT * FROM students")) == 6
