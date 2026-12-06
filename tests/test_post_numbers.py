from io import BytesIO

import pymupdf
from flask import Flask

import migrations
from database import database_connection
from post_numbers import FIXED_PRICE_START, next_post_number
from test_migrations import EVENT_FORM


def post_form(type_id, name):
    return {
        "type": str(type_id),
        "sciname": "Testus testus",
        "popname": name,
        "min_price": "",
        "fixed_price": "75" if type_id == 2 else "",
        "description": "Beskrivning",
    }


def pdf_text(response):
    with pymupdf.open(stream=response.data, filetype="pdf") as document:
        return "\n".join(page.get_text() for page in document)


def test_migration_seeds_auction_numbers_above_deleted_legacy_ids(database):
    path, query = database
    query("INSERT INTO posts (obj_id, seller_id, type) VALUES (812, 2, '2')")
    query("DELETE FROM posts WHERE obj_id = 812")
    app = Flask(__name__)
    app.config["DATABASE"] = path
    migrations.migrate_database(app)
    migrations.migrate_database(app)

    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [(101,), (102,)]
    with database_connection(app, immediate=True) as conn:
        assert next_post_number(conn, "fixed_price") == FIXED_PRICE_START
        assert next_post_number(conn, "auction") == 813


def test_separate_series_work_through_labels_reports_and_sales(client, login, database, monkeypatch):
    _, query = database
    assert login().status_code == 302
    assert client.post("/register_many_posts", data=post_form(2, "Ny fastprispost")).status_code == 200
    assert client.post("/register_many_posts", data=post_form(1, "Ny auktionspost")).status_code == 200
    assert query("SELECT obj_id, plain_name FROM posts ORDER BY obj_id") == [
        (101, "Auktionspost"), (102, "Fastprispost"), (103, "Ny auktionspost"),
        (FIXED_PRICE_START, "Ny fastprispost"),
    ]
    assert client.get("/json/102").get_json()["type"] == "fixed_price"
    assert client.get(f"/json/{FIXED_PRICE_START}").get_json()["type"] == "fixed_price"
    assert client.get("/json/103").get_json()["type"] == "auction"

    assert login("admin").status_code == 302
    import zlabels

    real_barcode = zlabels.code128.Code128
    barcode_values = []

    def record_barcode(value, *args, **kwargs):
        barcode_values.append(value)
        return real_barcode(value, *args, **kwargs)

    monkeypatch.setattr(zlabels.code128, "Code128", record_barcode)
    label_text = pdf_text(client.get("/all_labels/2"))
    assert str(FIXED_PRICE_START) in label_text
    assert str(FIXED_PRICE_START) in barcode_values
    assert "0102" in barcode_values
    assert client.get(f"/label_preview/{FIXED_PRICE_START}.png").mimetype == "image/png"
    assert str(FIXED_PRICE_START) in pdf_text(client.get("/receipt/2"))

    assert client.post("/auktion", data={
        "post_id": "103", "price": "80", "sale_type": "auktion", "submit": "Skicka",
    }).status_code == 200
    monkeypatch.setattr("swish_qr.urlopen", lambda *args, **kwargs: BytesIO(b"synthetic-png"))
    assert client.post("/swish_qr", json={"items": [
        {"post_id": FIXED_PRICE_START, "price": 75},
    ]}).status_code == 200
    assert client.post("/loppis", data={
        "post_id": str(FIXED_PRICE_START), "price": "75",
    }).status_code == 302
    assert query("SELECT obj_id, sold_on FROM posts WHERE sold_on IS NOT NULL ORDER BY obj_id") == [
        (103, "auktion"), (FIXED_PRICE_START, "fasta bordet"),
    ]


def test_pdf_confirmation_ignores_posts_registered_after_download(client, login, database):
    _, query = database
    assert login("admin").status_code == 302
    assert client.post("/admin_register_many_posts", data={
        **post_form(2, "Högt nummer"), "seller_select": "2",
    }).status_code == 200
    response = client.get("/unprinted_labels")
    token = response.headers["X-Label-Download-Token"]
    assert str(FIXED_PRICE_START) in pdf_text(response)

    assert client.post("/admin_register_many_posts", data={
        **post_form(1, "Lägsta nya nummer"), "seller_select": "2",
    }).status_code == 200
    assert client.get(f"/unprinted_labels?mark_printed_through={FIXED_PRICE_START}").status_code == 409
    assert query("SELECT DISTINCT label_printed FROM posts") == [("no",)]
    assert client.post("/confirm_label_print", data={"download_token": token}).status_code == 204
    assert query("SELECT obj_id, label_printed FROM posts ORDER BY obj_id") == [
        (101, "yes"), (102, "yes"), (103, "no"), (FIXED_PRICE_START, "yes"),
    ]


def test_ids_restart_between_events(client, login, database):
    _, query = database
    assert login("admin").status_code == 302
    for category in (1, 2):
        assert client.post("/admin_register_many_posts", data={
            **post_form(category, "Registrerad i första tillfället"), "seller_select": "2",
        }).status_code == 200
    query("DELETE FROM posts WHERE obj_id IN (?, ?)", (103, FIXED_PRICE_START))
    for category in (1, 2):
        assert client.post("/admin_register_many_posts", data={
            **post_form(category, "Ny efter radering"), "seller_select": "2",
        }).status_code == 200
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [
        (101,), (102,), (104,), (FIXED_PRICE_START + 1,),
    ]
    old_token = client.get("/all_labels").headers["X-Label-Download-Token"]

    assert client.post("/create_event", data={
        **EVENT_FORM,
        "admin_name": "Ny admin",
        "admin_address": "Testvägen 1",
        "admin_email": "next-admin@example.invalid",
        "admin_phone": "",
        "admin_aquarium_club": "TK",
        "admin_password": "test-password",
    }).status_code == 200
    for category in (1, 2):
        assert client.post("/admin_register_many_posts", data={
            **post_form(category, "Registrerad i nästa tillfälle"), "seller_select": "1",
        }).status_code == 200
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [
        (1,), (FIXED_PRICE_START,),
    ]
    assert client.post("/confirm_label_print", data={"download_token": old_token}).status_code == 409
    assert query("SELECT DISTINCT label_printed FROM posts") == [("no",)]


def test_full_auction_series_rolls_back_mixed_registration(client, login, database):
    _, query = database
    query("UPDATE post_number_sequences SET last_id = max_id WHERE sale_type = 'auction'")
    assert login("admin").status_code == 302

    data = post_form(2, "Fastpris före full auktion")
    auction = post_form(1, "Nummer saknas")
    response = client.post("/admin_register_many_posts", data={
        **{key: [value, auction[key]] for key, value in data.items()},
        "seller_select": "2",
    })
    assert response.status_code == 409
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [(101,), (102,)]

    assert client.post("/admin_register_many_posts", data={
        **data, "seller_select": "2",
    }).status_code == 200
    assert query("SELECT MAX(obj_id) FROM posts") == [(FIXED_PRICE_START,)]


def test_upgrade_preserves_existing_large_numbers(database):
    path, query = database
    app = Flask(__name__)
    app.config["DATABASE"] = path
    with database_connection(app, immediate=True) as conn:
        for version, migration in enumerate(migrations._MIGRATIONS[:10], 1):
            migration(conn)
            conn.execute(f"PRAGMA user_version = {version}")
        conn.execute("INSERT INTO posts (obj_id, seller_id, type) VALUES (100000, 2, '2')")
        conn.execute("UPDATE post_number_sequences SET last_id = 100000 WHERE sale_type = 'fixed_price'")
    migrations.migrate_database(app)
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [(101,), (102,), (100000,)]
    with database_connection(app, immediate=True) as conn:
        assert next_post_number(conn, "fixed_price") == 1000
        assert next_post_number(conn, "auction") == 103
        conn.execute("UPDATE post_number_sequences SET last_id = 9998 WHERE sale_type = 'fixed_price'")
        assert next_post_number(conn, "fixed_price") == 9999
        from post_numbers import PostNumberExhausted
        import pytest
        with pytest.raises(PostNumberExhausted):
            next_post_number(conn, "fixed_price")


def test_repairs_already_migrated_empty_fixed_price_series(database):
    path, query = database
    app = Flask(__name__)
    app.config["DATABASE"] = path
    with database_connection(app, immediate=True) as conn:
        for version, migration in enumerate(migrations._MIGRATIONS[:11], 1):
            migration(conn)
            conn.execute(f"PRAGMA user_version = {version}")
        conn.execute("UPDATE post_number_sequences SET last_id = 9999 WHERE sale_type = 'fixed_price'")
    migrations.migrate_database(app)
    migrations.migrate_database(app)
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [(101,), (102,)]
    with database_connection(app, immediate=True) as conn:
        assert next_post_number(conn, "fixed_price") == 1000


def test_repair_does_not_reuse_deleted_four_digit_numbers(database):
    path, query = database
    app = Flask(__name__)
    app.config["DATABASE"] = path
    with database_connection(app, immediate=True) as conn:
        for version, migration in enumerate(migrations._MIGRATIONS[:11], 1):
            migration(conn)
            conn.execute(f"PRAGMA user_version = {version}")
        conn.execute("INSERT INTO posts (obj_id, seller_id, type) VALUES (9999, 2, '2')")
        conn.execute("DELETE FROM posts WHERE obj_id = 9999")
        conn.execute("UPDATE post_number_sequences SET last_id = 9999 WHERE sale_type = 'fixed_price'")
    migrations.migrate_database(app)
    assert query("SELECT last_id FROM post_number_sequences WHERE sale_type = 'fixed_price'") == [(9999,)]
