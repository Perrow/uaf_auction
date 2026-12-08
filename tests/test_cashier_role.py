import io


def test_cashier_role_and_sales_access(client, login, database, monkeypatch):
    import swish_qr

    _, query = database
    login()
    assert client.post("/cashier/2", data={"cashier": "1"}).location == "/"
    assert query("SELECT is_cashier FROM sellers WHERE seller_id = 2") == [(0,)]
    login("admin")
    assert client.post("/cashier/2", data={"cashier": "1"}).location == "/list_seller_actions"
    assert query("SELECT is_cashier, isAdmin FROM sellers WHERE seller_id = 2") == [(1, "no")]
    assert "Ta bort kassabehörighet" in client.get("/list_seller_actions").get_data(as_text=True)

    assert login().location == "/loppis"
    assert client.get("/").location == "/loppis"
    page = client.get("/loppis")
    assert page.status_code == 200
    assert b'href="/auktion"' in page.data
    for route in ("/list", "/list_my_posts", "/register_many_posts", "/list_seller_actions",
                  "/display_two", "/get_database/", "/reports/payments"):
        assert client.get(route).status_code == 403
    assert client.post("/cashier/2", data={"cashier": "0"}).status_code == 403

    assert client.get("/auktion").status_code == 200
    assert client.get("/json/102").status_code == 200
    assert client.get("/json_display_state").status_code == 200
    assert client.post("/json_display_state", json={"post_id": 101}).status_code == 403
    assert client.post("/auktion", data={
        "post_id": "101", "price": "80", "sale_type": "auktion", "submit": "Skicka"
    }).status_code == 200
    assert query("SELECT sold_on FROM posts WHERE obj_id = 101") == [("auktion",)]

    monkeypatch.setattr(swish_qr, "urlopen", lambda *args, **kwargs: io.BytesIO(b"test QR"))
    qr = client.post("/swish_qr", json={"items": [{"post_id": 102, "price": 60}]})
    assert qr.status_code == 200
    assert client.post("/loppis", data={"post_id": "102", "price": "60"}).status_code == 302
    assert query("SELECT sold_on, sold_by FROM posts WHERE obj_id = 102") == [("fasta bordet", "2")]

    login("admin")
    assert client.post("/cashier/2", data={"cashier": "0"}).location == "/list_seller_actions"
    assert login().location == "/"
    assert client.get("/loppis").location == "/"
