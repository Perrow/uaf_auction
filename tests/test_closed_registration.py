from io import BytesIO


LONG_DESCRIPTION = "Lång beskrivning av akvarieposten. " * 22


def registration_data():
    return {
        "type": "2",
        "sciname": "Testus testus",
        "popname": "Ny fastprispost",
        "min_price": "",
        "fixed_price": "75",
        "description": LONG_DESCRIPTION,
        "extra_label_0": "yes",
    }


def edit_data(post_id, **changes):
    return {
        "post_id": str(post_id),
        "master_type": "2",
        "sciname": "Testus testus",
        "popname": "Ändrad fastprispost",
        "min_price": "",
        "fixed_price": "80",
        "description": LONG_DESCRIPTION,
        **changes,
    }


def close_registration(client, login):
    assert login("admin").status_code == 302
    response = client.post("/open_close_registration", data={"close_registration_button": "yes"})
    assert response.status_code == 302


def test_closed_registration_blocks_seller_post_but_can_be_reopened(client, login, database):
    _, query = database
    close_registration(client, login)
    assert login().status_code == 302

    response = client.post("/register_many_posts", data=registration_data(), follow_redirects=True)
    assert "stängd" in response.get_data(as_text=True)
    assert query("SELECT obj_id FROM posts ORDER BY obj_id") == [(101,), (102,)]
    assert query("SELECT post_id FROM extra_labels") == []
    assert client.post("/admin_register_many_posts", data={
        **registration_data(), "seller_select": "2",
    }).location == "/"
    assert query("SELECT COUNT(*) FROM posts") == [(2,)]

    assert login("admin").status_code == 302
    assert client.post("/open_close_registration", data={"open_registration_button": "yes"}).status_code == 302
    assert login().status_code == 302
    response = client.post("/register_many_posts", data=registration_data())
    assert response.status_code == 302
    assert response.location == "/list_my_posts"
    html = client.get(response.location).get_data(as_text=True)
    assert "Ny fastprispost" in html
    assert "1 poster registrerade." in html
    (post_id,), = query("SELECT obj_id FROM posts WHERE plain_name = 'Ny fastprispost'")
    assert query("SELECT post_id FROM extra_labels") == [(post_id,)]


def test_denied_edit_preserves_post_and_extra_label(client, login, database):
    _, query = database
    query("UPDATE posts SET seller_id = 1 WHERE obj_id = 101")
    query("INSERT INTO extra_labels (post_id, text, fee, fee_locked) VALUES (101, 'A', 5, 1), (102, 'B', 6, 1)")
    assert login().status_code == 302
    assert client.post("/edit_post/101", data=edit_data(101, extra_label="yes")).status_code == 302

    close_registration(client, login)
    assert login().status_code == 302
    response = client.post("/edit_post/102", data=edit_data(102), follow_redirects=True)
    assert "stängd" in response.get_data(as_text=True)
    assert query("SELECT obj_id, plain_name FROM posts ORDER BY obj_id") == [
        (101, "Auktionspost"), (102, "Fastprispost"),
    ]
    assert query("SELECT post_id, text, fee FROM extra_labels ORDER BY post_id") == [
        (101, "A", 5), (102, "B", 6),
    ]


def test_closed_registration_keeps_administration_and_event_operations(client, login, database, monkeypatch):
    _, query = database
    close_registration(client, login)
    assert client.get("/list_seller_posts/2").status_code == 200
    assert client.get("/edit_post/102").status_code == 200
    assert client.post("/edit_post/102", data=edit_data(102, extra_label="yes")).status_code == 302
    assert query("SELECT plain_name, fixed_price FROM posts WHERE obj_id = 102") == [
        ("Ändrad fastprispost", 80),
    ]
    assert query("SELECT post_id FROM extra_labels") == [(102,)]
    assert client.post("/admin_register_many_posts", data={
        **registration_data(), "seller_select": "2",
    }).status_code == 200
    assert query("SELECT seller_id FROM posts WHERE plain_name = 'Ny fastprispost'") == [(2,)]

    assert client.get("/check_in_seller/2").status_code == 302
    assert client.get("/list_post_checkin/2").status_code == 200
    assert query("SELECT DISTINCT is_checked_in FROM posts") == [("yes",)]
    assert client.get("/all_labels/2").data.startswith(b"%PDF")
    assert client.get("/display_two").status_code == 200
    assert client.post("/json_display_state", json={"post_id": 101}).get_json()["post_id"] == 101
    assert client.post("/auktion", data={
        "post_id": "101", "price": "120", "sale_type": "auktion", "submit": "Skicka",
    }).status_code == 200

    monkeypatch.setattr("swish_qr.urlopen", lambda *args, **kwargs: BytesIO(b"synthetic-png"))
    assert client.get("/loppis").status_code == 200
    assert client.post("/swish_qr", json={"items": [{"post_id": 102, "price": 80}]}).status_code == 200
    assert client.post("/loppis", data={"post_id": "102", "price": "80"}).status_code == 302
    assert query("SELECT sold_on FROM posts WHERE obj_id IN (101, 102) ORDER BY obj_id") == [
        ("auktion",), ("fasta bordet",),
    ]
    assert client.get("/economic_report_view").data.startswith(b"%PDF")
