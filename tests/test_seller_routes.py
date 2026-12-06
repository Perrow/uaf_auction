from flask import url_for


SELLER_LISTS = (
    "list_seller_actions",
    "list_seller_checkin",
    "list_seller_info",
)
SELLER_ACTIONS = (
    "delete_seller",
    "check_in_seller",
    "check_out_seller",
    "close_seller",
    "unclose_seller",
    "make_admin",
    "demote_admin",
)


def test_seller_route_names_and_aliases(app):
    with app.test_request_context():
        for endpoint in (*SELLER_LISTS, *SELLER_ACTIONS):
            assert url_for(endpoint) == f"/{endpoint}"
        for endpoint in SELLER_ACTIONS:
            assert url_for(endpoint, seller_id=2) == f"/{endpoint}/2"


def test_seller_administration_requires_admin(client, login, database):
    _, query = database
    protected_urls = [f"/{endpoint}" for endpoint in SELLER_LISTS]
    protected_urls.extend(f"/{endpoint}/2" for endpoint in SELLER_ACTIONS)

    for path in protected_urls:
        response = client.get(path)
        assert response.status_code == 302
        assert response.location.startswith("/login?")

    assert login().status_code == 302
    for path in protected_urls:
        response = client.get(path)
        assert response.status_code == 302
        assert response.location == "/"

    assert query("SELECT isAdmin, has_checked_in, is_closed FROM sellers WHERE seller_id = 2") == [
        ("no", "no", "no")
    ]
    assert query("SELECT COUNT(*) FROM posts WHERE seller_id = 2") == [(2,)]


def test_seller_lists_and_closing(client, login, database):
    _, query = database
    assert login("admin").status_code == 302
    for endpoint in SELLER_LISTS:
        response = client.get(f"/{endpoint}", follow_redirects=True)
        assert response.status_code == 200
        assert "Testsäljare" in response.get_data(as_text=True)

    for endpoint, closed in (("close_seller", "yes"), ("unclose_seller", "no")):
        response = client.get(f"/{endpoint}/2", headers={"Referer": "/list_seller_checkin"})
        assert response.status_code == 302
        assert response.location == "/list_seller_checkin"
        assert query("SELECT is_closed FROM sellers WHERE seller_id = 2") == [(closed,)]
        assert query("SELECT is_closed FROM posts WHERE seller_id = 2 ORDER BY obj_id") == [
            (closed,), (closed,)
        ]


def test_revoke_admin_removes_access_in_existing_session(app, client, login, database):
    _, query = database
    query("UPDATE sellers SET seller_id = 12 WHERE seller_id = 2")
    other = app.test_client()
    credentials = {"username": "seller@example.invalid", "password": "synthetic-password"}

    assert login("admin").status_code == 302
    assert client.get("/make_admin/12").status_code == 302
    assert query("SELECT isAdmin FROM sellers WHERE seller_id = 12") == [("yes",)]
    assert other.post("/login", data=credentials).status_code == 302
    assert other.get("/list_seller_actions").status_code == 200
    assert b'href="/demote_admin/12"' in client.get("/list_seller_actions").data

    assert client.get("/demote_admin/12").status_code == 302
    assert query("SELECT isAdmin FROM sellers WHERE seller_id = 12") == [("no",)]
    assert other.get("/list_seller_actions").location == "/"
    assert b'href="/make_admin/12"' in client.get("/list_seller_actions").data


def test_last_admin_cannot_revoke_own_access(client, login, database):
    _, query = database
    login("admin")
    assert client.get("/demote_admin/1").status_code == 302
    assert query("SELECT isAdmin FROM sellers WHERE seller_id = 1") == [("yes",)]
