"""Connection and transaction handling for the application's SQLite database."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from flask import current_app


def database_path(app=None):
    if app is None:
        app = current_app
    return Path(app.config["DATABASE"]).absolute()


@contextmanager
def database_connection(app=None, *, timeout=5.0, immediate=False):
    """Own a short connection and commit or roll back its transaction on exit."""
    with closing(sqlite3.connect(database_path(app), timeout=timeout)) as conn, conn:
        if immediate:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
