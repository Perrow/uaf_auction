import io
import json

import pymupdf


def test_login_logout_and_permissions(client, login):
    assert "/login" in client.get("/list_seller_actions").location
    assert login(password="wrong").status_code == 401
    assert login().status_code == 302
    assert client.get("/list_my_posts").status_code == 200
    assert client.get("/list_seller_actions").location == "/"
    assert client.get("/logout").status_code == 302
    assert "/login" in client.get("/list_my_posts").location


def test_admin_can_check_seller_in_and_out(client, login, database):
    _, query = database
    login("admin")
    assert b"Tests" in client.get("/list_seller_actions").data
    for route, status in (("check_in_seller", "yes"), ("check_out_seller", "no")):
        assert client.get(f"/{route}/2", headers={"Referer": "/list_seller_actions"}).status_code == 302
        assert query("SELECT has_checked_in FROM sellers WHERE seller_id = 2") == [(status,)]


def test_seller_registers_edits_and_deletes_own_post(client, login, database):
    _, query = database
    login()
    assert b'id="register_form"' in client.get("/register_many_posts").data
    data = {
        "type": "2", "sciname": "Testus novus", "popname": "Ny post",
        "min_price": "", "fixed_price": "50", "description": "Lång beskrivning. " * 24,
        "extra_label_0": "yes",
    }
    assert client.post("/register_many_posts", data=data).status_code in (200, 302)
    (post_id, seller_id), = query("SELECT obj_id, seller_id FROM posts WHERE plain_name = 'Ny post'")
    assert seller_id == 2
    assert query("SELECT text FROM extra_labels WHERE post_id = ?", (post_id,))[0][0]

    updated = dict(data, post_id=str(post_id), master_type="2", fixed_price="55")
    assert client.post(f"/edit_post/{post_id}", data=updated).status_code == 302
    assert query("SELECT fixed_price FROM posts WHERE obj_id = ?", (post_id,)) == [(55,)]

    assert client.get(f"/delete_post/{post_id}", headers={"Referer": "/list_my_posts"}).status_code == 302
    assert query("SELECT 1 FROM posts WHERE obj_id = ?", (post_id,)) == []


def test_closed_registration_blocks_seller_edit_and_delete(client, login, database):
    _, query = database
    login()
    query("UPDATE auction_info SET registration_open = 'no'")
    assert b'id="register_form"' not in client.get("/register_many_posts").data
    for route in ("edit_post", "delete_post"):
        response = client.get(f"/{route}/101", headers={"Referer": "/list_my_posts"})
        assert response.location == "/list_my_posts"
    assert query("SELECT plain_name FROM posts WHERE obj_id = 101") == [("Auktionspost",)]


def test_labels_preview_and_print_status(client, login, database, monkeypatch):
    import server_printing

    _, query = database
    query("INSERT INTO extra_labels (post_id, text, fee) VALUES (102, 'Extra beskrivning', 10)")
    login("admin")
    for route in ("/label_preview/102.png", "/label_preview/102/extra.png"):
        image = client.get(route)
        assert image.status_code == 200
        assert image.mimetype == "image/png"
        assert image.data.startswith(b"\x89PNG\r\n\x1a\n")

    response = client.get("/all_labels/2")
    assert response.status_code == 200
    with pymupdf.open(stream=response.data, filetype="pdf") as pdf:
        text = "".join(page.get_text() for page in pdf)
    assert "Fastprispost" in text
    assert "Extra beskrivning" in text
    assert query("SELECT DISTINCT label_printed FROM posts") == [("no",)]

    jobs = []
    monkeypatch.setattr(server_printing, "server_print", lambda pdf, printer: jobs.append((pdf, printer)))
    assert client.get("/all_labels_print/2").status_code == 204
    assert jobs[0][0].startswith(b"%PDF")
    assert jobs[0][1] == "label"
    assert query("SELECT DISTINCT label_printed FROM posts") == [("yes",)]


def test_auction_display_and_sale(client, login, database):
    _, query = database
    login("admin")
    for route in ("/display_one", "/display_two", "/display_two_next"):
        assert client.get(route).status_code == 200
    assert client.post("/json_display_state", json={"post_id": 101}).get_json()["post_id"] == 101
    assert client.get("/json_display_state").get_json()["post_id"] == 101
    sale = {"post_id": "101", "price": "80", "sale_type": "auktion", "submit": "Skicka"}
    assert client.post("/auktion", data=sale).status_code == 200
    assert query("SELECT sold_on, sold_price FROM posts WHERE obj_id = 101") == [("auktion", 80)]
    assert client.get("/json_latest_auction_sale").get_json()["sale"]["obj_id"] == 101


def test_cashier_confirms_swish_payment(client, login, database, monkeypatch):
    import swish_qr

    _, query = database
    login()
    assert client.post("/swish_qr", json={}).status_code == 403
    login("admin")
    assert client.get("/loppis").status_code == 200
    assert client.post("/swish_qr", json={}).status_code == 400
    assert client.post("/loppis", data={"post_id": "102", "price": "60"}).status_code == 302
    assert query("SELECT sold_on FROM posts WHERE obj_id = 102") == [(None,)]

    def mock_swish(request, timeout):
        payload = json.loads(request.data)
        assert payload["amount"] == {"value": 60.0, "editable": False}
        assert payload["message"]["value"].startswith("Referens: ")
        return io.BytesIO(b"synthetic QR image")

    monkeypatch.setattr(swish_qr, "urlopen", mock_swish)
    qr = client.post("/swish_qr", json={"items": [{"post_id": 102, "price": 60}]})
    assert qr.status_code == 200
    assert qr.data == b"synthetic QR image"
    assert qr.headers["X-Swish-Amount"] == "60.00"
    payment_id = int(qr.headers["X-Payment-Id"])
    assert query("SELECT confirmed_at FROM payments WHERE payment_id = ?", (payment_id,)) == [(None,)]

    assert client.post("/loppis", data={"post_id": "102", "price": "60"}).status_code == 302
    assert query("SELECT sold_on, sold_price, payment_id FROM posts WHERE obj_id = 102") == [
        ("fasta bordet", 60, payment_id)
    ]
    assert query("SELECT confirmed_at IS NOT NULL FROM payments WHERE payment_id = ?", (payment_id,)) == [(1,)]
    assert client.get("/reports/payments").status_code == 200


def test_economic_report_deducts_commission_and_caps_extra_label_fee(client, login, database, monkeypatch):
    import make_economic_report_pdf

    _, query = database
    query("UPDATE posts SET sold_price = 60, sold_on = 'fasta bordet' WHERE obj_id = 102")
    query("INSERT INTO extra_labels (post_id, text, fee) VALUES (102, 'Extra beskrivning', 100)")
    login("admin")

    captured = []
    original = make_economic_report_pdf.EconomicReport.make_pdf

    def capture(self, *args, **kwargs):
        captured.append(args)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(make_economic_report_pdf.EconomicReport, "make_pdf", capture)
    report = client.get("/economic_report_view")
    assert report.status_code == 200
    assert report.data.startswith(b"%PDF")
    assert captured[0][0][0][3:6] == [60, 12, 0]
    assert captured[0][0][0][9] == 48


def test_startup_upgrades_legacy_database_and_preserves_posts(app, client, database, login):
    _, query = database
    routes = {rule.endpoint for rule in app.url_map.iter_rules()}
    assert {"extra_label_preview_image", "display_state_api", "swish_qr_image",
            "forgot_password", "payment_report"} <= routes
    assert {row[1] for row in query("PRAGMA table_info(posts)")} >= {"payment_id", "label_printed"}
    assert login("admin").status_code == 302
    assert client.get("/json_auction_post_limit_status").status_code == 200
    assert {row[1] for row in query("PRAGMA table_info(auction_info)")} >= {
        "extra_label_fee", "max_registered_posts"
    }
    assert query("SELECT obj_id, plain_name FROM posts ORDER BY obj_id") == [
        (101, "Auktionspost"), (102, "Fastprispost")
    ]


def test_startup_reuses_initialized_application(app):
    from application import get_application

    original_routes = tuple(app.url_map.iter_rules())
    assert get_application() is app
    assert tuple(app.url_map.iter_rules()) == original_routes


def test_seller_and_admin_registration_rules_for_blank_names(client, login, database):
    _, query = database
    data = {
        "type": "2", "sciname": "", "popname": "", "min_price": "",
        "fixed_price": "10", "description": "Post utan namn", "seller_select": "2",
    }
    login()
    assert client.post("/register_many_posts", data=data).status_code in (200, 302)
    assert query("SELECT seller_id FROM posts WHERE description = ?", (data["description"],)) == []

    login("admin")
    assert client.post("/admin_register_many_posts", data=data).status_code == 200
    assert query("SELECT seller_id FROM posts WHERE description = ?", (data["description"],)) == [(2,)]
