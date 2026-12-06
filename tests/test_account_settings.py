import re
from urllib.parse import urlsplit

import bcrypt


def profile_form(client, **changes):
    page = client.get("/konto").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page)[1]
    return {
        "csrf_token": token,
        "name": "Testsäljare",
        "address": "Testvägen 2",
        "phone": "0700000000",
        "aquarium_club": "Ny förening",
        "email": "seller@example.invalid",
        **changes,
    }


def mail_sink(monkeypatch):
    import account_settings

    sent = []
    monkeypatch.setattr(account_settings, "send_confirmation_email", lambda *args: sent.append(args))
    return sent


def test_seller_edits_own_profile_without_changing_internal_fields(client, login, database):
    _, query = database
    assert client.get("/konto").status_code == 302
    login()
    assert "Testsäljare" in client.get("/konto").get_data(as_text=True)
    form = profile_form(client, name="Nytt namn", seller_id="1", isAdmin="yes", is_cashier="1")
    assert client.post("/konto", data={**form, "csrf_token": "fel"}).status_code == 400
    assert client.post("/konto", data=form).status_code == 302
    assert query("SELECT seller_id, name, isAdmin, is_cashier FROM sellers ORDER BY seller_id") == [
        (1, "Testadmin", "yes", 0), (2, "Nytt namn", "no", 0)
    ]
    assert query("SELECT address, phone, aquarium_club FROM sellers WHERE seller_id = 2") == [
        ("Testvägen 2", "0700000000", "Ny förening")
    ]
    query("UPDATE sellers SET is_cashier = 1 WHERE seller_id = 2")
    assert client.get("/konto").status_code == 403
    assert b'href="/konto"' not in client.get("/loppis").data


def test_email_change_reauthenticates_and_stays_pending_until_confirmation(app, client, login, database, monkeypatch):
    _, query = database
    sent = mail_sink(monkeypatch)
    login()
    form = profile_form(client, email="new@example.invalid")
    assert client.post("/konto", data={**form, "current_password": "fel"}).status_code == 400
    assert not sent
    assert client.post("/konto", data={**form, "current_password": "synthetic-password"}).status_code == 302
    assert sent[0][0] == "new@example.invalid"
    assert query("SELECT email FROM sellers WHERE seller_id = 2") == [("seller@example.invalid",)]
    confirmation = urlsplit(sent[0][1]).path
    guest = app.test_client()
    assert guest.get(confirmation).status_code == 200
    assert query("SELECT email FROM sellers WHERE seller_id = 2") == [("seller@example.invalid",)]
    assert guest.post(confirmation).status_code == 200
    assert guest.post(confirmation).status_code == 400
    assert query("SELECT email, confirmed_at IS NOT NULL FROM seller_email_confirmation WHERE seller_id = 2") == [
        ("new@example.invalid", 1)
    ]
    assert guest.post("/login", data={"username": "new@example.invalid", "password": "synthetic-password"}).status_code == 302


def test_email_change_rejects_bad_addresses_and_stale_links(client, login, database, monkeypatch):
    _, query = database
    sent = mail_sink(monkeypatch)
    login()
    form = profile_form(client, current_password="synthetic-password")
    for address in ("@invalid", "admin@example.invalid"):
        assert client.post("/konto", data={**form, "email": address}).status_code == 400
    assert not sent
    for address in ("first@example.invalid", "second@example.invalid"):
        assert client.post("/konto", data={**form, "email": address}).status_code == 302
    assert client.post(urlsplit(sent[0][1]).path).status_code == 400
    password = bcrypt.hashpw(b"changed-password", bcrypt.gensalt(rounds=4))
    query("UPDATE sellers SET password = ? WHERE seller_id = 2", (password,))
    assert client.post(urlsplit(sent[1][1]).path).status_code == 400
    assert query("SELECT email FROM sellers WHERE seller_id = 2") == [("seller@example.invalid",)]


def test_email_confirmation_revokes_existing_password_reset_and_refuses_old_address(
    app, client, login, database, monkeypatch
):
    from password_reset import _create_reset_token

    sent = mail_sink(monkeypatch)
    with app.app_context():
        reset_token = _create_reset_token(2, "seller@example.invalid")
    assert client.get(f"/reset_password/{reset_token}").status_code == 200
    login()
    assert client.post("/konto", data=profile_form(
        client, email="new@example.invalid", current_password="synthetic-password"
    )).status_code == 302
    assert client.post(urlsplit(sent[0][1]).path).status_code == 200
    assert client.get(f"/reset_password/{reset_token}").status_code == 400
    with app.app_context():
        assert _create_reset_token(2, "seller@example.invalid") is None
        assert _create_reset_token(2, "new@example.invalid") is not None
