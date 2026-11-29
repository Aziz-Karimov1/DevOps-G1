import pytest

from app import create_app
from app.db import get_db


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite")})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def query(app):
    """Run a SQL query against the test database and return all rows."""
    def run(sql, params=()):
        with app.app_context():
            return get_db().execute(sql, params).fetchall()
    return run
