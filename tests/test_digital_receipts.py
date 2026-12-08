import io
import json
from urllib.error import URLError

from werkzeug.datastructures import MultiDict

from test_migrations import EVENT_FORM
from receipt_codes import ALPHABET, decode_receipt_code


def mock_swish(monkeypatch):
    import swish_qr

    sent = []

    def send(request, **kwargs):
        sent.append(json.loads(request.data))
        return io.BytesIO(b"mocked QR")

    monkeypatch.setattr(swish_qr, "urlopen", send)
    return sent


def get_code(qr):
    return qr.headers["X-Swish-Message"].split("Kvitto: ")[1]


def test_receipt_is_stable_and_survives_post_edits_and_event_reset(app, client, login, database, monkeypatch):
    _, query = database
    query("UPDATE posts SET seller_id = 1, type = 2 WHERE obj_id = 101")
    sent = mock_swish(monkeypatch)
    login("admin")
    items = {"items": [{"post_id": 101, "price": "40.50"}, {"post_id": 102, "price": 60}]}
    created = client.post("/swish_qr", json=items)
    assert created.status_code == 200
    assert client.get("/loppis").status_code == 200
    retry = client.post("/swish_qr", json=items)
    code = get_code(created)
    assert len(code) == 8
    assert set(code) <= set(ALPHABET)
    assert decode_receipt_code(code)[:2] == (1, 6)
    assert len(sent[0]["message"]["value"]) <= 50
    assert sent[0]["message"]["value"] == sent[1]["message"]["value"]
    assert created.headers["X-Payment-Id"] == retry.headers["X-Payment-Id"]
    assert query("SELECT COUNT(*) FROM payments") == [(1,)]

    buyer = app.test_client()
    assert "Hämta kvitto" in buyer.get("/hamta-kvitto").get_data(as_text=True)
    assert buyer.post("/hamta-kvitto", data={"receipt_code": code}).status_code == 404

    form = MultiDict([("post_id", "101"), ("price", "40.50"), ("post_id", "102"), ("price", "60"),
                      ("checkout_payment_id", created.headers["X-Payment-Id"])])
    assert client.post("/loppis", data=form).status_code == 302
    assert client.post("/loppis", data=form).status_code == 302
    assert query("SELECT COUNT(*) FROM digital_receipts") == [(1,)]

    query("UPDATE posts SET plain_name = 'Nytt namn', sold_price = 999")
    query("UPDATE auction_info SET event_name = 'Ändrat namn'")
    receipt = buyer.post("/hamta-kvitto", data={"receipt_code": code})
    assert receipt.status_code == 200
    alias = code.lower().replace("0", "o").replace("1", "i")
    assert buyer.post("/hamta-kvitto", data={"receipt_code": alias}).data == receipt.data
    assert receipt.headers["Cache-Control"] == "no-store"
    assert b"Auktionspost" in receipt.data and b"40,50 kr" in receipt.data
    assert b"Fastprispost" in receipt.data and b"60,00 kr" in receipt.data
    assert b"100,50 kr" in receipt.data
    assert b"Testauktion" in receipt.data
    assert b"example.invalid" not in receipt.data
    assert b"Kontrollera genomf" in receipt.data

    assert client.post("/create_event", data={
        **EVENT_FORM,
        "admin_name": "Ny admin",
        "admin_address": "",
        "admin_email": "next-admin@example.invalid",
        "admin_phone": "",
        "admin_aquarium_club": "TK",
        "admin_password": "test-password",
    }).status_code == 200
    query("INSERT INTO posts (obj_id, seller_id, type, plain_name, fixed_price) VALUES (101, 1, 2, 'Ny vara', 99)")
    assert buyer.post("/hamta-kvitto", data={"receipt_code": code}).data == receipt.data
    new_qr = client.post("/swish_qr", json={"items": [{"post_id": 101, "price": 99}]})
    assert new_qr.status_code == 200
    assert decode_receipt_code(get_code(new_qr))[:2] == (1, 7)


def test_cancel_invalidates_code_and_rejects_stale_confirmation(app, client, login, database, monkeypatch):
    _, query = database
    mock_swish(monkeypatch)
    login("admin")
    items = {"items": [{"post_id": 102, "price": 60}]}
    created = client.post("/swish_qr", json=items)
    payment_id = created.headers["X-Payment-Id"]
    stranger = app.test_client()
    assert stranger.post("/loppis/avbryt", json={"payment_id": payment_id}).status_code == 302
    assert query("SELECT COUNT(*) FROM pending_receipts") == [(1,)]

    assert client.post("/loppis/avbryt", json={"payment_id": payment_id}).status_code == 204
    retry = client.post("/swish_qr", json=items)
    assert get_code(retry) != get_code(created)
    assert client.post("/loppis", data={
        "post_id": 102, "price": 60, "checkout_payment_id": payment_id,
    }).status_code == 302
    assert query("SELECT COUNT(*) FROM digital_receipts") == [(0,)]
    assert client.post("/loppis", data={
        "post_id": 102, "price": 60, "checkout_payment_id": retry.headers["X-Payment-Id"],
    }).status_code == 302
    assert stranger.post("/hamta-kvitto", data={"receipt_code": get_code(retry)}).status_code == 200
    assert stranger.post("/hamta-kvitto", data={"receipt_code": get_code(created)}).status_code == 404


def test_failed_qr_and_lookup_limits(client, login, database, monkeypatch):
    import receipt_routes
    import swish_qr

    _, query = database
    login("admin")

    def fail(*args, **kwargs):
        raise URLError("test")

    monkeypatch.setattr(swish_qr, "urlopen", fail)
    items = {"items": [{"post_id": 102, "price": 60}]}
    assert client.post("/swish_qr", json=items).status_code == 502
    assert client.post("/loppis", data={"post_id": 102, "price": 60}).status_code == 302
    assert query("SELECT COUNT(*) FROM digital_receipts") == [(0,)]
    mock_swish(monkeypatch)
    assert client.post("/swish_qr", json=items).status_code == 200
    assert query("SELECT COUNT(*) FROM payments") == [(1,)]
    for _ in range(receipt_routes.MAX_ATTEMPTS):
        assert client.post("/hamta-kvitto", data={"receipt_code": "a" * 8}).status_code == 404
    assert client.post("/hamta-kvitto", data={"receipt_code": "a" * 8}).status_code == 429
    assert client.post("/hamta-kvitto", data={"receipt_code": "a" * 8},
                       environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code == 404
