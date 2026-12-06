import re
from io import BytesIO
import sqlite3

import pytest


CORRECTION_URL = "/posts/101/mark-unsold"


def record_existing_sale(query):
    query(
        """
        UPDATE posts
        SET sold_on = 'auktion', sold_price = 80, sold_by = '2',
            time_stamp_sold = '2026-12-01 11:15:00'
        WHERE obj_id = 101
        """
    )


def confirmation_from_form(response):
    match = re.search(r'name="confirmation" value="([^"]+)"', response.get_data(as_text=True))
    assert match is not None
    return match.group(1)


def test_admin_can_correct_confirmed_sale_once(client, login, database, monkeypatch):
    import make_economic_report_pdf

    _, query = database
    record_existing_sale(query)
    query("INSERT INTO extra_labels (post_id, text, fee) VALUES (101, 'Extra beskrivning', 10)")
    login("admin")

    preview = client.get(CORRECTION_URL)
    rendered = preview.get_data(as_text=True)
    assert "Post 101 · Auktionspost" in rendered
    assert "Eventuell återbetalning hanteras separat" in rendered
    token = confirmation_from_form(preview)
    assert CORRECTION_URL in client.get("/list").get_data(as_text=True)
    assert query("SELECT sold_on FROM posts WHERE obj_id = 101") == [("auktion",)]

    client.post(CORRECTION_URL, data={"confirmation": "invalid"})
    assert query("SELECT COUNT(*) FROM sale_corrections") == [(0,)]
    corrected = client.post(CORRECTION_URL, data={"confirmation": token})
    assert corrected.location == "/list"
    repeated = client.post(CORRECTION_URL, data={"confirmation": token}, follow_redirects=True)
    assert "Posten är redan osåld." in repeated.get_data(as_text=True)
    assert CORRECTION_URL not in client.get("/list").get_data(as_text=True)
    assert query("SELECT sold_on, sold_price, sold_by, time_stamp_sold FROM posts WHERE obj_id = 101") == [
        ("unsold", None, None, None),
    ]
    assert query(
        """
        SELECT post_id, seller_id, previous_sold_on, previous_sold_price, previous_sold_by,
               previous_sold_at, corrected_by, corrected_by_name, corrected_at IS NOT NULL,
               event_name, event_date
        FROM sale_corrections
        """
    ) == [(101, 2, "auktion", 80, "2", "2026-12-01 11:15:00", "1", "Testadmin", 1, "Testauktion", "2026-12-01")]
    assert query("SELECT fee FROM extra_labels WHERE post_id = 101") == [(10,)]

    details = client.get("/json/101").get_json()
    assert (details["sold_on"], details["sold_price"]) == ("unsold", None)
    assert client.get("/json_sold").get_json()["sold_auction"] == 0
    assert client.get("/json_latest_auction_sale").get_json() == {"sale": None}

    captured = []
    original = make_economic_report_pdf.EconomicReport.make_pdf

    def capture(self, *args, **kwargs):
        captured.append(args)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(make_economic_report_pdf.EconomicReport, "make_pdf", capture)
    assert client.get("/economic_report_view").status_code == 200
    assert captured[0][0][0][3:6] == [0, 0, 0]


def test_correction_refuses_linked_payment_and_closed_seller(client, login, database):
    _, query = database
    record_existing_sale(query)
    login("admin")
    token = confirmation_from_form(client.get(CORRECTION_URL))

    query("UPDATE sellers SET is_closed = 'yes' WHERE seller_id = 2")
    response = client.post(CORRECTION_URL, data={"confirmation": token}, follow_redirects=True)
    assert "Kontrollera avräkningen" in response.get_data(as_text=True)
    query("UPDATE sellers SET is_closed = 'no' WHERE seller_id = 2")
    query("INSERT INTO payments (payment_id, reference, amount, created_at, confirmed_at) VALUES (9, '20260009', 140, '2026-12-01', '2026-12-01')")
    query("UPDATE posts SET payment_id = 9, sold_on = 'fasta bordet' WHERE obj_id = 101")
    query("UPDATE posts SET payment_id = 9, sold_on = 'fasta bordet', sold_price = 60 WHERE obj_id = 102")

    response = client.post(CORRECTION_URL, data={"confirmation": token}, follow_redirects=True)
    assert "registrerad betalning" in response.get_data(as_text=True)
    form = {"post_id": "101", "price": "95", "sale_type": "auktion"}
    assert client.post("/auktion", data={**form, "submit": "Osåld"}).location == CORRECTION_URL
    assert client.post("/auktion", data={**form, "submit": "Skicka"}).status_code == 200
    assert query("SELECT sold_on, sold_price, payment_id FROM posts ORDER BY obj_id") == [
        ("fasta bordet", 80, 9), ("fasta bordet", 60, 9),
    ]
    assert query("SELECT amount, confirmed_at FROM payments WHERE payment_id = 9") == [(140, "2026-12-01")]
    assert query("SELECT COUNT(*) FROM sale_corrections") == [(0,)]


def test_seller_and_cashier_cannot_correct_and_cashier_can_register_initial_unsold(client, login, database):
    _, query = database
    record_existing_sale(query)
    login("admin")
    token = confirmation_from_form(client.get(CORRECTION_URL))
    login()
    assert CORRECTION_URL not in client.get("/list").get_data(as_text=True)
    assert client.post(CORRECTION_URL, data={"confirmation": token}).location == "/"

    query("UPDATE sellers SET is_cashier = 1 WHERE seller_id = 2")
    assert client.post(CORRECTION_URL, data={"confirmation": token}).status_code == 403
    form = {"price": "99", "sale_type": "auktion"}
    for action in ("Osåld", "Skicka"):
        response = client.post("/auktion", data={**form, "post_id": "101", "submit": action})
        assert "redan en registrerad försäljning" in response.get_data(as_text=True)
    assert client.post("/auktion", data={**form, "post_id": "102", "submit": "Osåld"}).status_code == 200
    assert query("SELECT sold_on, sold_price FROM posts WHERE obj_id = 102") == [("unsold", None)]
    assert client.post("/auktion", data={**form, "post_id": "102", "submit": "Skicka"}).status_code == 200
    assert query("SELECT sold_on, sold_price FROM posts ORDER BY obj_id") == [("auktion", 80), ("auktion", 99)]
    assert query("SELECT COUNT(*) FROM sale_corrections") == [(0,)]


def test_confirmation_rejects_changed_sale_and_audit_rolls_back_on_failed_update(client, login, database):
    _, query = database
    record_existing_sale(query)
    login("admin")
    token = confirmation_from_form(client.get(CORRECTION_URL))
    query("UPDATE posts SET sold_price = 100 WHERE obj_id = 101")

    response = client.post(CORRECTION_URL, data={"confirmation": token}, follow_redirects=True)
    assert "Försäljningen har ändrats" in response.get_data(as_text=True)
    assert query("SELECT COUNT(*) FROM sale_corrections") == [(0,)]

    current_token = confirmation_from_form(response)
    query("""
        CREATE TRIGGER reject_sale_correction BEFORE UPDATE ON posts
        BEGIN
            SELECT RAISE(ABORT, 'test-correction-failed');
        END
    """)
    with pytest.raises(sqlite3.IntegrityError, match="test-correction-failed"):
        client.post(CORRECTION_URL, data={"confirmation": current_token})
    assert query("SELECT COUNT(*) FROM sale_corrections") == [(0,)]
    assert query("SELECT sold_on, sold_price FROM posts WHERE obj_id = 101") == [("auktion", 100)]


def test_old_unsold_price_is_excluded_from_economic_report(client, login, database):
    _, query = database
    query("UPDATE posts SET sold_on = 'unsold', sold_price = 99 WHERE obj_id = 101")
    login("admin")
    assert client.get("/json/101").get_json()["sold_price"] is None
    assert client.get("/economic_report_view").status_code == 200
    assert query("SELECT sold_on, sold_price FROM posts WHERE obj_id = 101") == [("unsold", 99)]


def test_corrected_unlinked_fast_price_post_can_be_sold_again(client, login, database, monkeypatch):
    import swish_qr

    _, query = database
    query("UPDATE posts SET sold_on = 'fasta bordet', sold_price = 60 WHERE obj_id = 102")
    login("admin")
    correction_url = "/posts/102/mark-unsold"
    token = confirmation_from_form(client.get(correction_url))
    assert client.post(correction_url, data={"confirmation": token}).location == "/list"

    monkeypatch.setattr(swish_qr, "urlopen", lambda *args, **kwargs: BytesIO(b"fake png"))
    qr = client.post("/swish_qr", json={"items": [{"post_id": 102, "price": "65"}]})
    assert qr.status_code == 200
    assert client.post("/loppis", data={"post_id": "102", "price": "65"}).status_code == 302
    assert query("SELECT sold_on, sold_price, payment_id IS NOT NULL FROM posts WHERE obj_id = 102") == [
        ("fasta bordet", 65, 1),
    ]
    assert query("SELECT previous_sold_on, previous_sold_price FROM sale_corrections") == [
        ("fasta bordet", 60),
    ]
