def test_health_is_public(anonymous):
    res = anonymous.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_overview_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Students who need attention" in res.data


def test_core_seed_data_loaded(query):
    assert len(query("SELECT * FROM courses")) == 3
    assert len(query("SELECT * FROM subjects")) == 10
    assert len(query("SELECT * FROM students")) == 6


def test_security_headers(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "no-store"
