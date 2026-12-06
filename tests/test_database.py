import sqlite3

import pytest
from flask import Flask

from database import database_connection


def test_database_connection_commits_and_closes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = Flask(__name__)
    app.config["DATABASE"] = "test.sqlite"

    with database_connection(app) as conn:
        conn.execute("CREATE TABLE example (value TEXT)")
        conn.execute("INSERT INTO example VALUES ('committed')")

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        conn.execute("SELECT value FROM example")
    with app.app_context(), database_connection() as reopened:
        assert reopened.execute("SELECT value FROM example").fetchall() == [("committed",)]


def test_immediate_transaction_locks_writers_and_rolls_back(tmp_path):
    app = Flask(__name__)
    app.config["DATABASE"] = tmp_path / "test.sqlite"
    with database_connection(app) as conn:
        conn.execute("CREATE TABLE example (value TEXT)")

    with pytest.raises(ValueError, match="cancel"):
        with database_connection(app, immediate=True) as conn:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                with database_connection(app, timeout=0, immediate=True):
                    pytest.fail("A second writer acquired the lock")
            conn.execute("INSERT INTO example VALUES ('rolled back')")
            raise ValueError("cancel")

    with database_connection(app, immediate=True) as conn:
        assert conn.execute("SELECT value FROM example").fetchall() == []
