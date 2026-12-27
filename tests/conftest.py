import pytest

from app import create_app
from app.auth import DEFAULT_DEMO_PASSWORD
from app.db import get_db


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite"),
                       "PASSWORD_HASH_METHOD": "pbkdf2:sha256:1000", "SECRET_KEY": "test"})


@pytest.fixture
def anonymous(app):
    return app.test_client()


@pytest.fixture
def login(app):
    """Return a new client signed in as the given user."""
    def run(username, password=DEFAULT_DEMO_PASSWORD):
        test_client = app.test_client()
        test_client.post("/login", data={"username": username, "password": password})
        return test_client
    return run


@pytest.fixture
def client(login):
    return login("admin")


@pytest.fixture
def query(app):
    """Run a SQL query against the test database and return all rows."""
    def run(sql, params=()):
        with app.app_context():
            return get_db().execute(sql, params).fetchall()
    return run
