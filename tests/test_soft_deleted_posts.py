from io import BytesIO

from test_post_numbers import pdf_text


def test_printed_deleted_posts_remain_available_for_sales(client, login, database, monkeypatch):
    _, query = database
    query("UPDATE posts SET label_printed = 'yes'")

    login()
    for post_id in (101, 102):
        assert client.get(f"/delete_post/{post_id}").status_code == 302
        assert client.get(f"/edit_post/{post_id}").status_code == 404

    assert query("SELECT obj_id, seller_id FROM posts WHERE deleted_at IS NOT NULL ORDER BY obj_id") == [
        (101, 2), (102, 2),
    ]
    assert "Auktionspost" not in client.get("/list_my_posts").get_data(as_text=True)
    assert "Fastprispost" not in client.get("/list?type=fixed_price").get_data(as_text=True)
    assert "Fastprispost" not in pdf_text(client.get("/my_labels/2"))

    login("admin")
    assert client.post("/json_display_state", json={"post_id": 101}).get_json()["post_id"] == 101
    assert client.get("/json/102").get_json()["type"] == "fixed_price"
    assert "Fastprispost" not in pdf_text(client.get("/all_labels/2"))
    assert client.post("/auktion", data={
        "post_id": "101", "price": "80", "sale_type": "auktion", "submit": "Skicka",
    }).status_code == 200
    monkeypatch.setattr("swish_qr.urlopen", lambda *args, **kwargs: BytesIO(b"synthetic-png"))
    assert client.post("/swish_qr", json={"items": [{"post_id": 102, "price": 60}]}).status_code == 200
    assert client.post("/loppis", data={"post_id": "102", "price": "60"}).status_code == 302
    assert query("SELECT seller_id, sold_on, sold_price FROM posts ORDER BY obj_id") == [
        (2, "auktion", 80), (2, "fasta bordet", 60),
    ]
    assert "Testsäljare" in pdf_text(client.get("/economic_report_view"))


def test_unprinted_unsold_post_is_removed_but_sale_is_retained(client, login, database):
    _, query = database
    query("INSERT INTO extra_labels (post_id, text, fee) VALUES (101, 'Test', 10)")
    query("UPDATE posts SET sold_on = 'fasta bordet', sold_price = 60 WHERE obj_id = 102")

    login()
    assert client.get("/delete_post/101").status_code == 302
    assert query("SELECT obj_id FROM posts WHERE obj_id = 101") == []
    assert query("SELECT post_id FROM extra_labels WHERE post_id = 101") == []
    assert client.get("/delete_post/102").status_code == 302
    assert query("SELECT obj_id FROM posts WHERE deleted_at IS NOT NULL") == [(102,)]


def test_deletion_obeys_ownership_and_manual_closure(client, login, database):
    _, query = database
    query("UPDATE posts SET seller_id = 1, label_printed = 'yes' WHERE obj_id = 101")
    query("UPDATE posts SET label_printed = 'yes' WHERE obj_id = 102")

    login()
    assert client.get("/delete_post/101").status_code == 302
    query("UPDATE auction_info SET registration_open = 'no'")
    assert client.get("/delete_post/102").status_code == 302
    assert query("SELECT obj_id FROM posts WHERE deleted_at IS NULL ORDER BY obj_id") == [(101,), (102,)]
