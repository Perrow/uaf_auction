import re

import post_message_routes


def _confirmation(response):
    return re.search(r'name="confirmation" value="([^"]+)"', response.get_data(as_text=True))[1]


def test_admin_previews_sends_and_logs_multiple_posts_without_duplicates(client, login, database, monkeypatch):
    _, query = database
    route = "/posts/101/message"
    calls = []
    monkeypatch.setattr(post_message_routes, "send_plain_text_email", lambda *args: calls.append(args))
    assert client.get(route).location.startswith("/login")
    login()
    assert client.get(route).location == "/"
    assert client.post(route, data={"post_id": ["101"], "message": "Hej!"}).location == "/"
    assert calls == []

    login("admin")
    assert route in client.get("/list").get_data(as_text=True)
    view = client.get(route).get_data(as_text=True)
    assert "seller@example.invalid" in view
    assert "value=\"101\" checked" in view

    review = client.post(route, data={"post_id": ["101", "102"], "message": "Hej om posterna!"})
    assert review.status_code == 200
    assert "Bekräfta och skicka" in review.get_data(as_text=True)
    assert calls == []
    confirmation = _confirmation(review)

    assert client.post(route, data={"confirmation": confirmation}).status_code == 302
    assert client.post(route, data={"confirmation": confirmation}).status_code == 302
    (recipient, subject, body), = calls
    assert recipient == "seller@example.invalid"
    assert subject == "Meddelande om dina registrerade poster"
    assert body.startswith("Hej om posterna!")
    assert "#101 – Auktionspost" in body
    assert "#102 – Fastprispost" in body
    assert query("SELECT actor_id, recipient, sent_at IS NOT NULL FROM post_messages") == [
        (1, "seller@example.invalid", 1),
    ]
    assert query("SELECT post_id FROM post_message_items ORDER BY post_id") == [(101,), (102,)]
    history = client.get("/posts/102/message").get_data(as_text=True)
    assert "Tidigare utskick om posten" in history
    assert "poster 101, 102" in history


def test_rejects_mixed_sellers_and_changed_recipient(client, login, database, monkeypatch):
    _, query = database
    route = "/posts/101/message"
    calls = []
    monkeypatch.setattr(post_message_routes, "send_plain_text_email", lambda *args: calls.append(args))
    login("admin")
    query("UPDATE posts SET seller_id = 1 WHERE obj_id = 102")
    assert client.post(route, data={"post_id": ["101", "102"], "message": "Hej!"}).status_code == 400
    confirmation = _confirmation(client.post(route, data={"post_id": ["101"], "message": "Hej!"}))
    query("UPDATE sellers SET email = 'changed@example.invalid' WHERE seller_id = 2")
    assert client.post(route, data={"confirmation": confirmation}).status_code == 409
    assert client.post(route, data={"confirmation": "invalid"}).status_code == 400
    assert calls == []
    assert query("SELECT COUNT(*) FROM post_messages") == [(0,)]


def test_smtp_failure_does_not_log_success_or_resend_same_confirmation(client, login, database, monkeypatch):
    _, query = database
    calls = []
    route = "/posts/101/message"

    def unavailable(*args):
        calls.append(args)
        raise RuntimeError("Synthetic SMTP failure")

    monkeypatch.setattr(post_message_routes, "send_plain_text_email", unavailable)
    login("admin")
    confirmation = _confirmation(client.post(route, data={"post_id": ["101"], "message": "Hej!"}))
    assert client.post(route, data={"confirmation": confirmation}).status_code == 302
    assert client.post(route, data={"confirmation": confirmation}).status_code == 302
    assert len(calls) == 1
    assert query("SELECT sent_at FROM post_messages") == [(None,)]
    assert "Tidigare utskick om posten" not in client.get(route).get_data(as_text=True)
