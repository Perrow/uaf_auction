import sqlite3

import bcrypt
import pytest
from flask import Flask

import migrations
from database import database_connection
from initial_admin import register_admin_command


def test_new_database_gets_defaults_but_no_credentials(tmp_path):
    app = Flask(__name__)
    app.config["DATABASE"] = tmp_path / "new.sqlite"

    migrations.migrate_database(app)
    migrations.migrate_database(app)

    with database_connection(app) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (len(migrations._MIGRATIONS),)
        assert conn.execute("SELECT COUNT(*) FROM sellers").fetchone() == (0,)
        assert conn.execute("SELECT registration_open FROM auction_info").fetchall() == [("no",)]
        assert conn.execute("SELECT COUNT(*) FROM used_types WHERE is_auction = 1").fetchone() == (6,)
        assert conn.execute("SELECT COUNT(*) FROM used_types WHERE is_auction = 0").fetchone() == (6,)

    register_admin_command(app)
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["create-admin", "--name", "Testadmin", "--email", "ADMIN@example.invalid"],
        input="test-password\ntest-password\n",
    )
    assert result.exit_code == 0, result.output
    with database_connection(app) as conn:
        email, role, password_hash = conn.execute("SELECT email, isAdmin, password FROM sellers").fetchone()
        assert (email, role) == ("admin@example.invalid", "yes")
        assert bcrypt.checkpw(b"test-password", password_hash)
    duplicate = runner.invoke(
        args=["create-admin", "--name", "Andra", "--email", "other@example.invalid"],
        input="test-password\ntest-password\n",
    )
    assert duplicate.exit_code == 1
    assert "redan en administratör" in duplicate.output


@pytest.mark.parametrize("existing_fee", [None, 17.50])
def test_pre_versioned_database_preserves_partial_schema_and_rows(database, existing_fee):
    path, query = database
    app = Flask(__name__)
    app.config["DATABASE"] = path
    query("ALTER TABLE auction_info ADD COLUMN extra_label_fee REAL DEFAULT 4")
    query("CREATE TABLE extra_labels (post_id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
    query("INSERT INTO extra_labels (post_id, text) VALUES (101, 'Befintlig etikett')")
    query("ALTER TABLE posts ADD COLUMN payment_id INTEGER")
    if existing_fee is not None:
        query("ALTER TABLE extra_labels ADD COLUMN fee REAL")
        query("UPDATE extra_labels SET fee = ?", [existing_fee])

    migrations.migrate_database(app)
    migrations.migrate_database(app)

    assert query("PRAGMA user_version") == [(len(migrations._MIGRATIONS),)]
    assert query("SELECT obj_id, plain_name, payment_id FROM posts ORDER BY obj_id") == [
        (101, "Auktionspost", None), (102, "Fastprispost", None)
    ]
    assert query("SELECT text, fee, fee_locked FROM extra_labels") == [
        ("Befintlig etikett", 4 if existing_fee is None else existing_fee, 1)
    ]
    assert query("SELECT COUNT(*) FROM sellers") == [(2,)]


def test_failed_migration_rolls_back_schema_and_version(tmp_path, monkeypatch):
    app = Flask(__name__)
    app.config["DATABASE"] = tmp_path / "broken.sqlite"

    def fail(conn):
        conn.execute("CREATE TABLE incomplete (value TEXT)")
        conn.execute("INSERT INTO no_such_table VALUES ('failure')")

    original_migrations = migrations._MIGRATIONS
    with monkeypatch.context() as patch:
        patch.setattr(migrations, "_MIGRATIONS", (original_migrations[0], fail))
        with pytest.raises(sqlite3.OperationalError, match="no_such_table"):
            migrations.migrate_database(app)

    with database_connection(app) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall() == []

    migrations.migrate_database(app)
    with database_connection(app) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (len(migrations._MIGRATIONS),)


EVENT_FORM = {
    "hosting_association": "Testklubb",
    "hosting_association_abrv": "TK",
    "city": "Uppsala",
    "event_name": "Nästa tillfälle",
    "date": "2027-01-01",
    "commission": "25",
    "extra_label_fee": "12.5",
    "event_description": "Ny beskrivning",
    "type": ["1", "2"],
}


def test_edit_event_keeps_registration_limit_and_auction_flags(client, login, database):
    _, query = database
    login("admin")
    query("UPDATE all_types SET is_auction = 1 WHERE type_id = 1")
    query("UPDATE auction_info SET max_registered_posts = 20")

    assert client.post("/edit_event", data=EVENT_FORM).status_code == 200
    assert query("SELECT event_name, registration_open, max_registered_posts FROM auction_info") == [
        ("Nästa tillfälle", "yes", 20)
    ]
    assert query("SELECT type_id, is_auction FROM used_types ORDER BY type_id") == [(1, 1), (2, 0)]


def test_create_event_resets_data_and_preserves_schema_and_preferences(client, login, database):
    _, query = database
    login("admin")
    query("UPDATE all_types SET is_auction = 1 WHERE type_id = 1")
    assert client.post("/json_display_state", json={"post_id": 101}).status_code == 200
    query("INSERT INTO printers VALUES ('paper', 'test-printer')")
    query("INSERT INTO extra_labels (post_id, text) VALUES (101, 'Gammal etikett')")
    schema = query("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name")

    response = client.post("/create_event", data={
        **EVENT_FORM,
        "admin_name": "Ny admin",
        "admin_address": "Testvägen 1",
        "admin_email": "next-admin@example.invalid",
        "admin_phone": "",
        "admin_aquarium_club": "TK",
        "admin_password": "test-password",
    })
    assert response.status_code == 200
    assert query("SELECT event_name, max_registered_posts FROM auction_info") == [("Nästa tillfälle", None)]
    assert query("SELECT seller_id, email FROM sellers") == [(1, "next-admin@example.invalid")]
    assert query("SELECT type_id, is_auction FROM used_types ORDER BY type_id") == [(1, 1), (2, 0)]
    assert query("SELECT * FROM posts") == []
    assert query("SELECT * FROM extra_labels") == []
    assert query("SELECT post_id FROM display_state") == [(None,)]
    assert query("SELECT * FROM printers") == [("paper", "test-printer")]
    assert query("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name") == schema
    assert query("PRAGMA user_version") == [(len(migrations._MIGRATIONS),)]


def test_create_event_rolls_back_old_data_when_admin_insert_fails(client, login, database):
    _, query = database
    login("admin")
    query("INSERT INTO extra_labels (post_id, text) VALUES (101, 'Sparad etikett')")
    query("""
        CREATE TRIGGER reject_new_admin BEFORE INSERT ON sellers
        BEGIN
            SELECT RAISE(ABORT, 'test-insert-failed');
        END
    """)

    with pytest.raises(sqlite3.IntegrityError, match="test-insert-failed"):
        client.post("/create_event", data={
            **EVENT_FORM,
            "admin_name": "Ny admin",
            "admin_address": "",
            "admin_email": "next-admin@example.invalid",
            "admin_phone": "",
            "admin_aquarium_club": "",
            "admin_password": "test-password",
        })

    assert query("SELECT COUNT(*) FROM sellers") == [(2,)]
    assert query("SELECT COUNT(*) FROM posts") == [(2,)]
    assert query("SELECT text FROM extra_labels") == [("Sparad etikett",)]
    assert query("SELECT event_name FROM auction_info") == [("Testauktion",)]
