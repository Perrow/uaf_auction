import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import bcrypt
import pytest


PASSWORD = "synthetic-password"


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "auction.sqlite"
    schema = Path(__file__).with_name("legacy_schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(schema)
        password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4))
        conn.executemany(
            """INSERT INTO sellers
               (seller_id, name, email, password, isAdmin, phone, aquarium_club,
                has_checked_in, is_closed)
               VALUES (?, ?, ?, ?, ?, '000', 'Testklubb', 'no', 'no')""",
            [
                (1, "Testadmin", "admin@example.invalid", password_hash, "yes"),
                (2, "Testsäljare", "seller@example.invalid", password_hash, "no"),
            ],
        )
        conn.execute(
            """INSERT INTO auction_info
               (hosting_association, hosting_association_abrv, city, event_name,
                year, date, commission, description, registration_open)
               VALUES ('Testklubb', 'TK', 'Uppsala', 'Testauktion',
                       '2026', '2026-12-01', 0.20, 'Test', 'yes')"""
        )
        for table in ("all_types", "used_types"):
            conn.executemany(
                f"INSERT INTO {table} VALUES (?, ?, ?, 'no', 'yes')",
                [(1, "Auktion", "auction"), (2, "Fastpris", "fixed_price")],
            )
        conn.executemany(
            """INSERT INTO posts
               (obj_id, seller_id, scientific_name, plain_name, quantity,
                description, type, fixed_price, label_printed, is_checked_in, is_closed)
               VALUES (?, 2, 'Testus testus', ?, 1, 'Testbeskrivning', ?, ?, 'no', 'no', 'no')""",
            [(101, "Auktionspost", 1, None), (102, "Fastprispost", 2, 60)],
        )

    def query(sql, params=()):
        with closing(sqlite3.connect(path)) as conn, conn:
            return conn.execute(sql, params).fetchall()

    return path, query


@pytest.fixture(params=["run_dev.py", "uaf.wsgi", "uaf.py"])
def app(database, monkeypatch, request):
    # Exercise the shipped startup script each time. The config read is replaced
    # before the application or any extensions open a connection.
    import sys

    from flask import Flask
    from flask.config import Config

    path, _ = database

    def load_test_config(config, filename):
        assert filename == "config.cfg"
        config.update(
            DATABASE=str(path),
            SECRET_KEY="synthetic-test-secret",
            TESTING=True,
            SWISH_NUMBER="0000000000",
        )
        return True

    for name in ("application", "uaf", "display_state", "email_confirmation", "event_prefill",
                 "extra_labels", "label_preview", "latest_sale", "payment_records",
                 "payment_report_pdf", "password_reset", "post_limit", "result_email",
                 "swish_qr"):
        monkeypatch.delitem(sys.modules, name, raising=False)

    def skip_server_start(app, **kwargs):
        assert app.testing

    monkeypatch.setattr(Flask, "run", skip_server_start)
    with patch.object(Config, "from_pyfile", load_test_config):
        from runpy import run_path

        monkeypatch.setattr(sys, "path", sys.path.copy())
        entry_point = Path(__file__).resolve().parents[1] / request.param
        run_name = "__main__" if request.param == "uaf.py" else None
        namespace = run_path(str(entry_point), run_name=run_name)
    application = namespace.get("application", namespace.get("app"))

    import smtplib
    import swish_qr
    import server_printing

    def unexpected_external_call(*args, **kwargs):
        pytest.fail("External calls must be mocked in tests")

    for name in ("SMTP", "SMTP_SSL"):
        monkeypatch.setattr(smtplib, name, unexpected_external_call)
    monkeypatch.setattr(swish_qr, "urlopen", unexpected_external_call)
    monkeypatch.setattr(server_printing, "server_print", unexpected_external_call)
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client):
    def sign_in(role="seller", password=PASSWORD):
        return client.post(
            "/login", data={"username": f"{role}@example.invalid", "password": password}
        )

    return sign_in
